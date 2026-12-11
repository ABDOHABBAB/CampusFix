#include "httplib.h"
#include "service.hpp"
#include <wincrypt.h>
#include <iostream>
#include <mutex>
#include <regex>
#include <tuple>

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_JPEG
#define STBI_ONLY_PNG
#include "stb_image.h"
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"

std::vector<unsigned char> sanitized_photo(const std::string& upload) {
    const auto start=upload.find(',');
    require(start!=std::string::npos && upload.size()-start<=7*1024*1024,"Photographs must be 5 MB or smaller.");
    const auto encoded=upload.substr(start+1);
    DWORD size=0;
    const DWORD format=CRYPT_STRING_BASE64 | CRYPT_STRING_STRICT;
    require(CryptStringToBinaryA(encoded.data(),static_cast<DWORD>(encoded.size()),format,nullptr,&size,nullptr,nullptr)
        && size>0 && size<=5*1024*1024,"Upload a valid photograph of 5 MB or smaller.");
    std::vector<unsigned char> input(size);
    require(CryptStringToBinaryA(encoded.data(),static_cast<DWORD>(encoded.size()),format,input.data(),&size,nullptr,nullptr),
        "The photograph could not be decoded.");
    const auto* data=input.data();
    int width=0,height=0,channels=0;
    require(stbi_info_from_memory(data,static_cast<int>(input.size()),&width,&height,&channels)!=0 &&
        width>0 && height>0 && 1LL*width*height<=20000000,"Upload a valid JPEG or PNG with at most 20 megapixels.");
    std::unique_ptr<unsigned char,decltype(&stbi_image_free)> pixels(
        stbi_load_from_memory(data,static_cast<int>(input.size()),&width,&height,&channels,3),stbi_image_free);
    require(pixels!=nullptr,"The photograph could not be decoded.");
    std::vector<unsigned char> output;
    const auto append=[](void* storage,void* bytes,int length) {
        auto& buffer=*static_cast<std::vector<unsigned char>*>(storage);
        const auto* first=static_cast<const unsigned char*>(bytes);
        buffer.insert(buffer.end(),first,first+length);
    };
    require(stbi_write_jpg_to_func(append,&output,width,height,3,pixels.get(),85)!=0,"The photograph could not be stored.");
    return output;
}

namespace {
const std::vector<std::string> status_options={"Submitted","Under Review","Assigned","In Progress","Resolved","Closed","Reopened","Rejected","Duplicate"};
const std::vector<std::string> priority_options={"Safety first","Teaching impact","Waiting time"};
const std::vector<std::string> assignment_options={"Least workload","Longest available","Balanced"};
const std::array<int,4> target_defaults={168,72,24,4};

void reply(httplib::Response& response,const Json& value) {
    response.set_header("Cache-Control","no-store");
    response.set_header("X-Content-Type-Options","nosniff");
    response.set_content(value.dump(-1,' ',false,Json::error_handler_t::replace),"application/json; charset=utf-8");
}

std::string session_cookie(const httplib::Request& request) {
    static const std::regex cookie(R"((?:^|;\s*)campusfix=([0-9a-f]{64})(?:;|$))");
    std::smatch match;
    const auto text=request.get_header_value("Cookie");
    return std::regex_search(text,match,cookie)?match[1].str():std::string{};
}
Json public_user(Json user) {
    if (user.is_object()) {
        user.erase("password_hash");
        user.erase("csrf");
    }
    return user;
}
std::string email_field(const Json& form) {
    const auto email=lower(field(form,"email","Email",254));
    static const std::regex valid(R"([^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+)");
    require(std::regex_match(email,valid),"Enter a valid email address.");
    return email;
}
int make_account(Database& db,const Json& form,const std::string& role) {
    const auto name=field(form,"name","Name",100);
    const auto email=email_field(form);
    const auto password=str(form,"password");
    require(password.size()>=8 && password.size()<=128,"Use a password between 8 and 128 characters.");
    return db.write("INSERT INTO user(name,email,password_hash,role) VALUES(?,?,?,?)",
        {name,email,password_hash(password,random_token(16)),role});
}
void availability(Database& db,int id,bool value) {
    db.write(R"(UPDATE technician_profile SET available_since=CASE WHEN available<>? THEN datetime('now')
        ELSE available_since END,available=? WHERE user_id=?)",{value,value,id});
}

std::set<std::string> words(std::string text) {
    for (auto& c:text) if (!std::isalnum(static_cast<unsigned char>(c))) c=' ';
    std::istringstream input(lower(text));
    std::set<std::string> result;
    for (std::string word;input>>word;) if (word.size()>2) result.insert(word);
    return result;
}
int similarity(const Json& a,const Json& b) {
    const auto score=[](const std::string& x,const std::string& y) {
        const auto first=words(x),second=words(y);
        std::vector<std::string> shared;
        std::set_intersection(first.begin(),first.end(),second.begin(),second.end(),std::back_inserter(shared));
        const auto total=first.size()+second.size();
        return total?static_cast<int>(200*shared.size()/total):0;
    };
    return std::max(score(str(a,"title"),str(b,"title")),score(str(a,"description"),str(b,"description")));
}
Json possible(Database& db,const Json& item,bool suggestions_only) {
    auto candidates=db.query(R"(SELECT id,title,description,created FROM incident WHERE id<>? AND room_id=? AND category=?
        AND status NOT IN ('Closed','Duplicate','Rejected','Resolved') ORDER BY created,id)",{item["id"],item["room_id"],item["category"]});
    for (auto& candidate:candidates) {
        const auto when=db.one("SELECT ABS(julianday(?)-julianday(?)) AS days",{candidate["created"],item["created"]});
        candidate["score"]=when["days"].get<double>()<=14?similarity(item,candidate):0;
        candidate.erase("description");
    }
    if (suggestions_only) std::erase_if(candidates.get_ref<Json::array_t&>(),[](const Json& entry) {
        return integer(entry,"score")<45;
    });
    std::stable_sort(candidates.begin(),candidates.end(),[](const Json& a,const Json& b) {
        return integer(a,"score")>integer(b,"score");
    });
    return candidates;
}

class Application {
    Database db;
    ActivityHistoryObserver history;
    ReporterNotificationObserver reporters;
    TechnicianNotificationObserver technicians;
    AdministratorNotificationObserver administrators;
    MaintenanceEventPublisher publisher;
    MaintenanceService service;
    std::mutex mutex;
    std::filesystem::path root;

    Json session(const std::string& token) {
        return db.one(R"(SELECT u.id,u.name,u.email,u.role,s.csrf,COALESCE(t.available,0) AS available
            FROM native_session s JOIN user u ON u.id=s.user_id LEFT JOIN technician_profile t ON t.user_id=u.id
            WHERE s.token=? AND s.expires>datetime('now'))",{token});
    }
    Json settings() {
        Json targets=Json::object();
        for (size_t i=0;i<priorities.size();++i)
            targets[priorities[i]]=std::stoi(service.setting("target_"+priorities[i],std::to_string(target_defaults[i])));
        return {{"priority_policy",service.setting("priority_policy","Safety first")},
                {"assignment_policy",service.setting("assignment_policy","Least workload")},{"targets",targets}};
    }
    void set_setting(const std::string& key,const std::string& value) {
        db.write("INSERT INTO setting(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",{key,value});
    }
    Json list(const Json& user,const httplib::Request& request) {
        auto ids=db.query(R"(SELECT id FROM incident WHERE
            (?='admin' OR (?='reporter' AND reporter_id=?) OR (?='technician' AND technician_id=?))
            ORDER BY created DESC,id DESC)",{user["role"],user["role"],user["id"],user["role"],user["id"]});
        Json result=Json::array();
        const auto q=lower(trim(request.get_param_value("q")));
        const auto status=request.get_param_value("status");
        const auto category=request.get_param_value("category");
        const auto building=request.get_param_value("building");
        const auto from=request.get_param_value("from"),to=request.get_param_value("to");
        RequestPrioritizer context(priority_policy(service.setting("priority_policy","Safety first")));
        for (const auto& row:ids) {
            auto item=service.find(integer(row,"id"));
            const auto date=str(item,"created").substr(0,10);
            if ((!q.empty() && lower(str(item,"title")).find(q)==std::string::npos && lower(str(item,"tracking")).find(q)==std::string::npos)
                || (!status.empty() && status!=str(item,"status")) || (!category.empty() && category!=str(item,"category"))
                || (!building.empty() && building!=std::to_string(integer(item,"building_id")))
                || (!from.empty() && date<from) || (!to.empty() && date>to)) continue;
            if (str(user,"role")=="admin") item["recommendation"]=context.recommend(item);
            item.erase("description");
            item.erase("resolution");
            result.push_back(std::move(item));
        }
        if (str(user,"role")=="admin" && request.get_param_value("sort")=="recommendation")
            std::stable_sort(result.begin(),result.end(),[](const Json& a,const Json& b) {
                return std::tuple{-a["recommendation"]["score"].get<double>(),str(a,"created"),integer(a,"id")}<
                       std::tuple{-b["recommendation"]["score"].get<double>(),str(b,"created"),integer(b,"id")};
            });
        return result;
    }
    Json detail(const Json& user,Json item) {
        const int id=integer(item,"id");
        require(service.visible(user,item),"You do not have access to this request.",403);
        const bool shared=str(user,"role")=="reporter" && integer(user,"id")!=integer(item,"reporter_id");
        auto activity=db.query(R"(SELECT a.*,u.name AS actor FROM activity a JOIN user u ON u.id=a.actor_id
            WHERE a.incident_id=? ORDER BY a.id DESC)",{id});
        item["shared"]=shared;
        if (shared) {
            item["description"]="";
            item["reporter"]="";
            std::erase_if(activity.get_ref<Json::array_t&>(),[](const Json& entry) {
                static const std::set<std::string> visible={"RequestAssigned","RequestStarted","RequestResolved","RequestClosed",
                    "RequestReopened","RequestReassigned","CommandUndone"};
                return !visible.contains(str(entry,"event"));
            });
        } else {
            const auto details=db.one("SELECT [values] FROM request_details WHERE incident_id=?",{id});
            item["details"]=details.is_null()?Json::object():Json::parse(str(details,"values"));
            item["attachments"]=db.query("SELECT id FROM attachment WHERE incident_id=? ORDER BY id",{id});
            item["feedback"]=db.one("SELECT rating,note FROM feedback WHERE incident_id=?",{id});
        }
        item["history"]=activity;
        if (integer(item,"primary_id")) {
            auto primary=service.find(integer(item,"primary_id"));
            if (service.visible(user,primary)) item["primary"]={{"id",primary["id"]},{"title",primary["title"]}};
        }
        if (str(user,"role")=="admin") {
            RequestPrioritizer priority(priority_policy(service.setting("priority_policy","Safety first")));
            TechnicianAssignmentContext assignment(assignment_policy(service.setting("assignment_policy","Least workload")));
            item["recommendation"]=priority.recommend(item);
            item["candidates"]=assignment.recommend(db,item);
            item["duplicates"]=db.query(R"(SELECT i.id,i.title,u.name AS reporter FROM incident i JOIN user u ON u.id=i.reporter_id
                WHERE i.primary_id=? ORDER BY i.id)",{id});
            item["primary_options"]=pre_assignment(str(item,"status"))?possible(db,item,false):Json::array();
            item["commands"]=db.query(R"(SELECT c.id,c.operation,c.version,c.reversible,c.created,c.undone_at,u.name AS actor
                FROM command_record c JOIN user u ON u.id=c.actor_id WHERE c.incident_id=? ORDER BY c.id DESC)",{id});
        }
        return item;
    }
    Json analytics(const Json& user,const httplib::Request& request) {
        auto records=list(user,request);
        auto targets=settings()["targets"];
        Json breakdown={{"status",Json::object()},{"category",Json::object()},{"building",Json::object()},
            {"priority",Json::object()},{"repairs",Json::object()},{"workload",Json::object()},{"recurrence",Json::object()}};
        auto increment=[](Json& group,const std::string& key){group[key]=group.value(key,0)+1;};
        Json overdue=Json::array(),ids=Json::array();
        int open=0,critical=0,assigned=0,progress=0,resolved=0;
        double total=0;
        for (const auto& i:records) {
            ids.push_back(i["id"]);
            const auto status=str(i,"status"),priority=str(i,"priority"),tech=str(i,"technician");
            increment(breakdown["status"],status);
            increment(breakdown["category"],str(i,"category"));
            increment(breakdown["building"],str(i,"building"));
            increment(breakdown["priority"],priority);
            increment(breakdown["recurrence"],str(i,"building")+" / "+str(i,"room")+" / "+str(i,"category"));
            open+=!terminal(status); critical+=priority=="Critical"; assigned+=status=="Assigned"; progress+=status=="In Progress";
            if (!terminal(status) && status!="Resolved" && i["age"].get<double>()>integer(targets,priority)) overdue.push_back(i);
            if (!tech.empty() && (status=="Assigned" || status=="In Progress")) increment(breakdown["workload"],tech);
            if (!i["resolved_at"].is_null()) {
                ++resolved;
                total+=db.one("SELECT (julianday(?)-julianday(?))*24 AS hours",{i["resolved_at"],i["created"]})["hours"].get<double>();
                if (!tech.empty()) increment(breakdown["repairs"],tech);
            }
        }
        for (auto it=breakdown["recurrence"].begin();it!=breakdown["recurrence"].end();)
            if (it.value().get<int>()<2) it=breakdown["recurrence"].erase(it); else ++it;
        auto recent=db.query(R"(SELECT a.event,a.created,i.id,i.title FROM activity a JOIN incident i ON i.id=a.incident_id
            WHERE i.id IN (SELECT value FROM json_each(?)) ORDER BY a.id DESC LIMIT 5)",{ids});
        return {{"summary",{{"Reports in range",records.size()},{"Open requests",open},{"Critical requests",critical},
            {"Assigned",assigned},{"In progress",progress},{"Resolved or closed",resolved},
            {"Average time to resolution",resolved?Json(std::round(total/resolved*10)/10):Json{}},{"Overdue",overdue.size()}}},
            {"breakdown",breakdown},{"overdue",overdue},{"recent",recent}};
    }
    Json admin_get(const std::string& path,const Json& user,const httplib::Request& request) {
        MaintenanceService::role(user,"admin");
        if (path=="/api/settings") return settings();
        if (path=="/api/analytics") return analytics(user,request);
        if (path=="/api/technicians") {
            return db.query(R"(SELECT u.id,u.name,u.email,p.available,
                (SELECT json_group_array(category) FROM specialization WHERE technician_id=u.id) AS specialties,
                (SELECT COUNT(*) FROM incident WHERE technician_id=u.id AND status IN ('Assigned','In Progress')) AS active,
                (SELECT COUNT(*) FROM incident WHERE technician_id=u.id AND status IN ('Resolved','Closed')) AS completed
                FROM user u JOIN technician_profile p ON p.user_id=u.id WHERE u.role='technician' ORDER BY u.name)");
        }
        if (path=="/api/duplicates") {
            Json groups=Json::array();
            for (auto& row:db.query("SELECT * FROM incident WHERE status IN ('Submitted','Under Review','Reopened') ORDER BY id DESC")) {
                auto matches=possible(db,row,true);
                if (!matches.empty()) groups.push_back({{"id",row["id"]},{"title",row["title"]},{"matches",matches}});
            }
            return groups;
        }
        if (path=="/api/activity") {
            int page=1;
            try {page=std::clamp(std::stoi(request.get_param_value("page")),1,1000000);} catch (const std::exception&) {}
            return {{"records",db.query(R"(SELECT a.*,i.title,u.name AS actor FROM activity a JOIN incident i ON i.id=a.incident_id
                JOIN user u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 21 OFFSET ?)",{(page-1)*20})},
                {"commands",db.query(R"(SELECT c.*,i.title,u.name AS actor FROM command_record c JOIN incident i ON i.id=c.incident_id
                    JOIN user u ON u.id=c.actor_id ORDER BY c.id DESC LIMIT 20)")},{"page",page}};
        }
        throw HttpError(404,"Page not found.");
    }
    Json admin_post(const std::string& path,const Json& user,const Json& form) {
        MaintenanceService::role(user,"admin");
        if (path=="/api/settings") {
            set_setting("priority_policy",option(form,"priority_policy",priority_options));
            set_setting("assignment_policy",option(form,"assignment_policy",assignment_options));
            for (const auto& priority:priorities) {
                const auto key="target_"+priority;
                const int hours=integer(form,key);
                require(hours>=1 && hours<=8760,"Enter a target between 1 and 8760 hours for each priority.");
                set_setting(key,std::to_string(hours));
            }
        } else if (path=="/api/technicians") {
            int id=integer(form,"user_id");
            if (!id) {
                id=make_account(db,form,"technician");
                db.write("INSERT INTO technician_profile(user_id,available,available_since) VALUES(?,1,datetime('now'))",{id});
            } else {
                require(!db.one("SELECT id FROM user WHERE id=? AND role='technician'",{id}).is_null(),"Technician not found.",404);
                db.write("UPDATE user SET name=? WHERE id=?",{field(form,"name","Name",100),id});
            }
            const auto chosen=form.value("specialty",Json::array());
            require(chosen.is_array() && !chosen.empty() && chosen.size()<=categories.size(),"Select at least one specialization.");
            db.write("DELETE FROM specialization WHERE technician_id=?",{id});
            for (auto& entry:chosen) {
                require(entry.is_string(),"Choose valid specializations.");
                const auto key=entry.get<std::string>();
                require(std::find(categories.begin(),categories.end(),key)!=categories.end(),"Choose valid specializations.");
                db.write("INSERT OR IGNORE INTO specialization(technician_id,category) VALUES(?,?)",{id,entry});
            }
            availability(db,id,str(form,"available")=="yes");
        } else if (path=="/api/campus") {
            const auto name=field(form,"name","Name",100);
            const int building=integer(form,"building");
            if (option(form,"kind",{"building","room"})=="room") {
                const int room=integer(form,"room_id");
                const auto floor=field(form,"floor","Floor",30);
                require(!db.one("SELECT id FROM building WHERE id=?",{building}).is_null(),"Building not found.",404);
                if (room) {
                    require(!db.one("SELECT id FROM room WHERE id=?",{room}).is_null(),"Room not found.",404);
                    db.write("UPDATE room SET building_id=?,name=?,floor=? WHERE id=?",{building,name,floor,room});
                } else db.write("INSERT INTO room(building_id,name,floor) VALUES(?,?,?)",{building,name,floor});
            } else if (building) {
                require(!db.one("SELECT id FROM building WHERE id=?",{building}).is_null(),"Building not found.",404);
                db.write("UPDATE building SET name=? WHERE id=?",{name,building});
            } else db.write("INSERT INTO building(name) VALUES(?)",{name});
        } else throw HttpError(404,"Page not found.");
        return {{"ok",true}};
    }
    void api(const httplib::Request& request,httplib::Response& response) {
        const auto path=request.path;
        const auto cookie=session_cookie(request);
        const auto user=session(cookie);
        if (request.method=="GET" && path=="/api/session") {
            const int unread=user.is_null()?0:integer(db.one("SELECT COUNT(*) AS n FROM notification WHERE user_id=? AND read_at IS NULL",{user["id"]}),"n");
            reply(response,{{"user",public_user(user)},{"csrf",user.is_null()?"":str(user,"csrf")},{"unread",unread}});
            return;
        }
        if (request.method=="POST") {
            require(request.get_header_value("X-CampusFix")=="1","Missing CampusFix request header.",403);
            auto form=request.body.empty()?Json::object():Json::parse(request.body);
            require(form.is_object(),"Expected a form object.");
            Transaction transaction(db);
            Json result={{"ok",true}};
            if (path=="/api/login") {
                const auto email=email_field(form);
                auto found=db.one("SELECT * FROM user WHERE email=?",{email});
                const auto pass=str(form,"password");
                const std::string dummy="pbkdf2-sha256$00000000000000000000000000000000$"+std::string(64,'0');
                const bool valid=verifies(pass,found.is_null()?dummy:str(found,"password_hash"));
                require(valid && !found.is_null(),"Check your email and password.",401);
                if (!cookie.empty()) db.write("DELETE FROM native_session WHERE token=?",{cookie});
                db.write("DELETE FROM native_session WHERE expires<=datetime('now')");
                const auto token=random_token(),csrf=random_token();
                db.write("INSERT INTO native_session(token,user_id,csrf,expires) VALUES(?,?,?,datetime('now','+12 hours'))",
                    {token,found["id"],csrf});
                response.set_header("Set-Cookie","campusfix="+token+"; HttpOnly; SameSite=Strict; Path=/");
                result={{"user",public_user(found)},{"csrf",csrf}};
            } else if (path=="/api/register") {
                make_account(db,form,"reporter");
            } else {
                require(!user.is_null(),"Sign in to continue.",401);
                require(request.get_header_value("X-CSRF-Token")==str(user,"csrf"),"Reload the page before submitting.",403);
                if (path=="/api/logout") {
                    db.write("DELETE FROM native_session WHERE token=?",{cookie});
                    response.set_header("Set-Cookie","campusfix=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/");
                } else if (path=="/api/requests") result["id"]=service.submit(user,form);
                else if (path=="/api/profile") {
                    db.write("UPDATE user SET name=? WHERE id=?",{field(form,"name","Name",100),user["id"]});
                    if (str(user,"role")=="technician") availability(db,integer(user,"id"),str(form,"available")=="yes");
                } else if (path=="/api/notifications") {
                    const int id=integer(form,"notification");
                    db.write("UPDATE notification SET read_at=datetime('now') WHERE user_id=? AND read_at IS NULL AND (?=0 OR id=?)",
                        {user["id"],id,id});
                } else if (request.matches.size()==3) {
                    const auto item=service.find(std::stoi(request.matches[1]));
                    require(service.visible(user,item),"You do not have access to this request.",403);
                    if (request.matches[2]=="action") service.update(user,item,form);
                    else {
                        MaintenanceService::role(user,"admin");
                        const auto action=str(form,"action");
                        CommandManager manager(service);
                        if (action=="undo") manager.undo(user,item,integer(form,"command"));
                        else if (action=="classify") service.classify(user,item,form);
                        else if (action=="duplicate") service.consolidate(user,item,integer(form,"primary"),field(form,"note","Reason",4000));
                        else manager.execute(user,item,*command_for(action,service,user,item,form));
                    }
                } else result=admin_post(path,user,form);
            }
            transaction.commit();
            reply(response,result);
            return;
        }
        require(!user.is_null(),"Sign in to continue.",401);
        if (path=="/api/locations") {
            reply(response,{{"buildings",db.query("SELECT * FROM building ORDER BY name")},
                {"rooms",db.query(R"(SELECT r.*,b.name AS building FROM room r JOIN building b ON b.id=r.building_id ORDER BY b.name,r.floor,r.name)")},
                {"categories",categories},{"statuses",status_options}});
        } else if (path=="/api/requests") reply(response,list(user,request));
        else if (path=="/api/notifications") {
            auto inbox=db.query(R"(SELECT n.id,n.read_at,a.event,a.created,i.id AS incident_id,i.title FROM notification n
                JOIN activity a ON a.id=n.activity_id JOIN incident i ON i.id=a.incident_id WHERE n.user_id=? ORDER BY n.id DESC)",{user["id"]});
            for (auto& message:inbox) {
                message["visible"]=service.visible(user,service.find(integer(message,"incident_id")));
                if (!flag(message,"visible")) message.erase("title");
            }
            reply(response,inbox);
        } else if (request.matches.size()==2 && path.starts_with("/api/requests/"))
            reply(response,detail(user,service.find(std::stoi(request.matches[1]))));
        else if (request.matches.size()==2 && path.starts_with("/api/attachments/")) {
            auto photo=db.one("SELECT incident_id,image FROM attachment WHERE id=?",{std::stoi(request.matches[1])});
            require(!photo.is_null(),"Photograph not found.",404);
            const auto item=service.find(integer(photo,"incident_id"));
            require(service.visible(user,item) && (str(user,"role")!="reporter" || item["reporter_id"]==user["id"]),
                "You do not have access to this photograph.",403);
            const auto& image=photo["image"].get_binary();
            response.set_header("Cache-Control","private, no-store");
            response.set_header("X-Content-Type-Options","nosniff");
            response.set_content(reinterpret_cast<const char*>(image.data()),image.size(),"image/jpeg");
        } else reply(response,admin_get(path,user,request));
    }
public:
    Application(const std::filesystem::path& database,const std::filesystem::path& root)
        :db(database),service(db,publisher),root(root) {
        for (const Observer* observer:std::array<const Observer*,4>{&history,&reporters,&technicians,&administrators})
            publisher.register_observer(*observer);
        auto schema=read_file(root/"cpp/schema.sql");
        schema=std::regex_replace(schema,std::regex("CREATE TABLE "), "CREATE TABLE IF NOT EXISTS ");
        schema=std::regex_replace(schema,std::regex("CREATE INDEX "), "CREATE INDEX IF NOT EXISTS ");
        db.exec(schema);
        db.exec("CREATE TABLE IF NOT EXISTS native_session(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES user(id),csrf TEXT NOT NULL,expires TEXT NOT NULL)");
    }
    void seed() {
        if (!db.one("SELECT id FROM user LIMIT 1").is_null()) return;
        Transaction transaction(db);
        db.exec("PRAGMA defer_foreign_keys=ON");
        db.exec(read_file(root/"cpp/demo.sql"));
        for (const auto& user:db.query("SELECT id,role FROM user")) {
            const auto role=str(user,"role");
            const auto password=role=="admin"?"Admin123!":role=="reporter"?"Student123!":"Tech123!";
            db.write("UPDATE user SET password_hash=? WHERE id=?",{password_hash(password,random_token(16)),user["id"]});
        }
        // Preserve relative ages while moving the demonstration dataset to the current day.
        const auto reference=db.one("SELECT max(created) AS date FROM activity");
        const auto delta=db.one("SELECT julianday('now')-julianday(?) AS days",{reference["date"]});
        for (const auto& [table,columns]:std::map<std::string,std::vector<std::string>>{
            {"incident",{"created","accepted_at","resolved_at"}},{"activity",{"created"}},
            {"command_record",{"created","undone_at"}},{"technician_profile",{"available_since"}}}) {
            for (const auto& column:columns) db.write("UPDATE "+table+" SET "+column+"=datetime(julianday("+column+")+?) WHERE "+
                column+" IS NOT NULL",{delta["days"]});
        }
        transaction.commit();
    }
    void admin(const Json& form) {
        Transaction transaction(db);
        make_account(db,form,"admin");
        transaction.commit();
    }
    bool serve(int port) {
        httplib::Server server;
        server.set_payload_max_length(8*1024*1024);
        const auto handle=[&](const httplib::Request& request,httplib::Response& response) {
            std::lock_guard<std::mutex> lock(mutex);
            try {api(request,response);}
            catch (const HttpError& error) {response.status=error.status; reply(response,{{"error",error.what()}});}
            catch (const Json::exception&) {response.status=400; reply(response,{{"error","Invalid form data."}});}
            catch (const std::out_of_range&) {response.status=404; reply(response,{{"error","Record not found."}});}
            catch (const std::exception& error) {
                std::cerr<<error.what()<<'\n'; response.status=500; reply(response,{{"error","CampusFix could not save or load this change."}});
            }
        };
        server.Get(R"(/api/requests/(\d+))",handle);
        server.Get(R"(/api/attachments/(\d+))",handle);
        server.Post(R"(/api/requests/(\d+)/(action|manage))",handle);
        server.Get(R"(/api/[a-z]+)",handle);
        server.Post(R"(/api/[a-z]+)",handle);
        server.Get("/static/campus.css",[&](const httplib::Request&,httplib::Response& out) {
            out.set_content(read_file(root/"app/static/campus.css"),"text/css; charset=utf-8");
        });
        server.Get("/static/campus.js",[&](const httplib::Request&,httplib::Response& out) {
            out.set_content(read_file(root/"app/static/campus.js"),"text/javascript; charset=utf-8");
        });
        server.Get("/static/native.js",[&](const httplib::Request&,httplib::Response& out) {
            out.set_content(read_file(root/"cpp/web.js"),"text/javascript; charset=utf-8");
        });
        server.Get(R"(/(?:about|login|register|dashboard|requests(?:/new|/\d+)?|notifications|profile|technicians|campus|settings|analytics|activity|duplicates)?)",
            [&](const httplib::Request&,httplib::Response& out) {
                out.set_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
                out.set_content(read_file(root/"cpp/index.html"),"text/html; charset=utf-8");
            });
        std::cout<<"CampusFix is listening on http://127.0.0.1:"<<port<<'\n'<<std::flush;
        return server.listen("127.0.0.1",port);
    }
};
}

int main(int argc,char** argv) {
    try {
        bool demo=false,reset=false,create_admin=false;
        int port=5000;
        for (int n=1;n<argc;++n) {
            const std::string arg=argv[n];
            if (arg=="--demo") demo=true;
            else if (arg=="--reset-demo") {demo=true;reset=true;}
            else if (arg=="--create-admin") create_admin=true;
            else if (arg=="--port" && n+1<argc) port=std::stoi(argv[++n]);
            else throw std::runtime_error("Usage: campusfix.exe [--demo | --reset-demo | --create-admin] [--port 5000]");
        }
        const auto root=std::filesystem::current_path();
        if (!std::filesystem::exists(root/"cpp/schema.sql")) throw std::runtime_error("Run CampusFix from the project directory.");
        std::filesystem::create_directories(root/"instance");
        const auto path=root/"instance"/(demo?"campusfix-cpp-demo.sqlite3":"campusfix-cpp.sqlite3");
        if (reset) {
            std::filesystem::remove(path);
            std::filesystem::remove(path.string()+"-wal");
            std::filesystem::remove(path.string()+"-shm");
        }
        Application application(path,root);
        if (demo) application.seed();
        if (reset) return 0;
        if (create_admin) {
            std::string name,email,password;
            std::cout<<"Administrator name: "; std::getline(std::cin,name);
            std::cout<<"Email: "; std::getline(std::cin,email);
            std::cout<<"Password: "<<std::flush;
            const HANDLE console=GetStdHandle(STD_INPUT_HANDLE);
            DWORD mode=0;
            const bool tty=GetConsoleMode(console,&mode)!=0;
            if (tty) SetConsoleMode(console,mode & ~ENABLE_ECHO_INPUT);
            std::getline(std::cin,password);
            if (tty) SetConsoleMode(console,mode);
            std::cout<<'\n';
            application.admin({{"name",name},{"email",email},{"password",password}});
            return 0;
        }
        require(port>0 && port<=65535,"Choose a valid TCP port.");
        return application.serve(port)?0:1;
    } catch (const std::exception& error) {
        std::cerr<<"CampusFix: "<<error.what()<<'\n';
        return 1;
    }
}
