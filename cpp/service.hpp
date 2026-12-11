#pragma once
#include "patterns.hpp"

std::vector<unsigned char> sanitized_photo(const std::string& upload);

class MaintenanceService {
    Subject& publisher;
public:
    Database& db;
    MaintenanceService(Database& db, Subject& publisher) : publisher(publisher),db(db) {}
    std::string setting(const std::string& key,const std::string& fallback) {
        const auto row=db.one("SELECT value FROM setting WHERE key=?",{key});
        return row.is_null()?fallback:str(row,"value");
    }
    Json find(int id) {
        auto item=db.one(R"(SELECT i.*,r.name AS room,r.floor,b.name AS building,b.id AS building_id,
            u.name AS reporter,t.name AS technician,(julianday('now')-julianday(i.created))*24 AS age
            FROM incident i JOIN room r ON r.id=i.room_id JOIN building b ON b.id=r.building_id
            JOIN user u ON u.id=i.reporter_id LEFT JOIN user t ON t.id=i.technician_id WHERE i.id=?)",{id});
        require(!item.is_null(),"Request not found.",404);
        return item;
    }
    static void role(const Json& user,const std::string& role_name) {
        require(str(user,"role")==role_name,"You do not have permission for this action.",403);
    }
    bool visible(const Json& user,const Json& item) {
        const int id=integer(user,"id");
        if (!id) return false;
        if (str(user,"role")=="admin") return true;
        if (str(user,"role")=="technician") return id==integer(item,"technician_id");
        return id==integer(item,"reporter_id") ||
            !db.one("SELECT id FROM incident WHERE primary_id=? AND reporter_id=?",{item["id"],id}).is_null();
    }
    void event(int id,const Json& user,const std::string& name,const Json& previous,const std::string& note) {
        publisher.notify_observers(db,{find(id),previous,integer(user,"id"),name,note});
    }
    void attach(int id,const Json& user,const Json& form) {
        const auto upload=str(form,"photo");
        if (!upload.empty()) db.write("INSERT INTO attachment(incident_id,uploader_id,image) VALUES(?,?,?)",
            {id,user["id"],Json::binary(sanitized_photo(upload))});
    }
    int submit(const Json& user,const Json& form) {
        role(user,"reporter");
        auto item=creator_for(form).create(form);
        const int room=integer(form,"room");
        require(!db.one("SELECT id FROM room WHERE id=?",{room}).is_null(),"Choose a campus location.");
        RequestPrioritizer context(priority_policy(setting("priority_policy","Safety first")));
        const int id=db.write(R"(INSERT INTO incident(tracking,title,description,category,room_id,reporter_id,status,
            priority,created,safety,impact,teaching,unusable,urgency,version)
            VALUES(?,?,?,?,?,?,'Submitted',?,datetime('now'),?,?,?,?,?,1))",
            {item["tracking"],item["title"],item["description"],item["category"],room,user["id"],context.recommend(item)["level"],
             item["safety"],item["impact"],item["teaching"],item["unusable"],item["urgency"]});
        db.write("INSERT INTO request_details(incident_id,[values]) VALUES(?,?)",{id,item["details"]});
        attach(id,user,form);
        event(id,user,"RequestSubmitted",nullptr,"Maintenance report submitted.");
        return id;
    }
    Json eligible(const Json& item,int technician) {
        auto user=db.one(R"(SELECT u.id,u.name FROM user u JOIN technician_profile p ON p.user_id=u.id
            JOIN specialization s ON s.technician_id=u.id WHERE u.id=? AND u.role='technician' AND p.available=1 AND s.category=?)",
            {technician,item["category"]});
        require(!user.is_null(),"Choose an available technician with the required specialization.");
        return user;
    }
    void assign(const Json& user,const Json& item,int technician,bool reassign) {
        role(user,"admin");
        const auto status=str(item,"status");
        require(item["accepted_at"].is_null() && (reassign?status=="Assigned":status=="Under Review" || status=="Reopened"),
                "Assignments can change only before a technician accepts the job.");
        require(integer(item,"technician_id")!=technician,"Select a different technician.");
        const auto worker=eligible(item,technician);
        db.write("UPDATE incident SET status='Assigned',technician_id=?,accepted_at=NULL,version=version+1 WHERE id=?",
            {technician,item["id"]});
        event(integer(item,"id"),user,reassign?"RequestReassigned":"RequestAssigned",item,"Assigned to "+str(worker,"name")+".");
    }
    void priority(const Json& user,const Json& item,const std::string& value) {
        role(user,"admin");
        require(!terminal(str(item,"status")) && value!=str(item,"priority") &&
                std::find(priorities.begin(),priorities.end(),value)!=priorities.end(),"Select a different priority on an open request.");
        db.write("UPDATE incident SET priority=?,version=version+1 WHERE id=?",{value,item["id"]});
        event(integer(item,"id"),user,"PriorityChanged",item,"Priority changed from "+str(item,"priority")+" to "+value+".");
    }
    void review(const Json& user,const Json& item,const std::string& value,const std::string& notes) {
        role(user,"admin");
        const auto status=str(item,"status");
        const bool allowed=pre_assignment(status) && (value=="Rejected" || (value=="Under Review" && status!="Under Review"));
        require(allowed,"That status transition is unavailable.");
        require(value!="Rejected" || !notes.empty(),"Enter a reason for rejection.");
        db.write("UPDATE incident SET status=?,version=version+1 WHERE id=?",{value,item["id"]});
        event(integer(item,"id"),user,value=="Rejected"?"RequestRejected":"RequestReviewed",item,
            notes.empty()?"Request opened for review.":notes);
    }
    void classify(const Json& user,const Json& item,const Json& form) {
        role(user,"admin");
        require(pre_assignment(str(item,"status")),"Classification can change only before assignment.");
        auto data=creator_for(form).classify(form);
        db.write("UPDATE request_details SET [values]=? WHERE incident_id=?",{data["details"],item["id"]});
        db.write("UPDATE incident SET category=?,safety=?,impact=?,unusable=?,urgency=?,version=version+1 WHERE id=?",
            {data["category"],data["safety"],data["impact"],data["unusable"],flag(data,"urgency")||flag(item,"urgency"),item["id"]});
        event(integer(item,"id"),user,"ClassificationChanged",item,"Classification verified as "+str(data,"category")+".");
    }
    void consolidate(const Json& user,const Json& item,int primary,const std::string& notes) {
        role(user,"admin");
        const auto other=find(primary);
        require(item["id"]!=primary && pre_assignment(str(item,"status")) && !terminal(str(other,"status")) &&
                other["status"]!="Resolved" && other["room_id"]==item["room_id"] && other["category"]==item["category"] &&
                db.one("SELECT id FROM incident WHERE primary_id=?",{item["id"]}).is_null(),
                "Choose a distinct open primary report in the same room and category.");
        require(!notes.empty(),"Enter a reason for consolidation.");
        db.write("UPDATE incident SET status='Duplicate',primary_id=?,version=version+1 WHERE id=?",{primary,item["id"]});
        event(integer(item,"id"),user,"RequestConsolidated",item,notes);
    }
    void update(const Json& user,const Json& item,const Json& form) {
        const auto action=str(form,"action");
        const auto status=str(item,"status");
        const auto actor=integer(user,"id");
        const bool owner=str(user,"role")=="reporter" && actor==integer(item,"reporter_id");
        const bool worker=str(user,"role")=="technician" && actor==integer(item,"technician_id");
        auto notes=trim(str(form,"note"));
        require(notes.size()<=4000,"Notes must be at most 4000 characters.");
        std::string name;
        const int id=integer(item,"id");
        if (action=="comment" && (owner || (worker && (status=="Assigned" || status=="In Progress")))) {
            notes=field(form,"note","Update",4000);
            name=worker?"ProgressUpdated":"ClarificationAdded";
            db.write("UPDATE incident SET version=version+1 WHERE id=?",{id});
        } else if (action=="accept" && worker && status=="Assigned" && item["accepted_at"].is_null()) {
            name="AssignmentAccepted"; notes="Technician accepted the job.";
            db.write("UPDATE incident SET accepted_at=datetime('now'),version=version+1 WHERE id=?",{id});
        } else if (action=="start" && worker && status=="Assigned" && !item["accepted_at"].is_null()) {
            name="RequestStarted"; notes="Maintenance work began.";
            db.write("UPDATE incident SET status='In Progress',version=version+1 WHERE id=?",{id});
        } else if (action=="resolve" && worker && status=="In Progress") {
            notes=field(form,"note","Repair notes",4000); name="RequestResolved";
            attach(id,user,form);
            db.write("UPDATE incident SET status='Resolved',resolved_at=datetime('now'),resolution=?,version=version+1 WHERE id=?",{notes,id});
        } else if (action=="close" && owner && status=="Resolved") {
            name="RequestClosed"; notes="Reporter confirmed the repair.";
            db.write("UPDATE incident SET status='Closed',version=version+1 WHERE id=?",{id});
        } else if (action=="reopen" && owner && status=="Resolved") {
            notes=field(form,"note","Reason for reopening",4000); name="RequestReopened";
            db.write(R"(UPDATE incident SET status='Reopened',technician_id=NULL,accepted_at=NULL,resolved_at=NULL,
                resolution=NULL,version=version+1 WHERE id=?)",{id});
        } else if (action=="feedback" && owner && status=="Closed") {
            const int rating=integer(form,"rating");
            require(rating>=1 && rating<=5,"Choose a rating between 1 and 5.");
            db.write("INSERT INTO feedback(incident_id,rating,note) VALUES(?,?,?)",{id,rating,notes});
            db.write("UPDATE incident SET version=version+1 WHERE id=?",{id});
            name="FeedbackSubmitted";
        } else throw HttpError(403,"That action is unavailable for the current request and role.");
        event(id,user,name,item,notes);
    }
    void restore(const Json& user,const Json& item,const Json& previous,const std::string& operation) {
        role(user,"admin");
        if (integer(previous,"technician_id") && previous["technician_id"]!=item["technician_id"])
            eligible(item,integer(previous,"technician_id"));
        const auto value=[&](const std::string& key) {return previous.contains(key)?previous[key]:item[key];};
        db.write("UPDATE incident SET status=?,priority=?,technician_id=?,version=version+1 WHERE id=?",
            {value("status"),value("priority"),value("technician_id"),item["id"]});
        event(integer(item,"id"),user,"CommandUndone",item,"Reversed "+operation+".");
    }
};

class Command {
protected:
    MaintenanceService& receiver;
    const Json& user;
    const Json& item;
    const Json& form;
public:
    Command(MaintenanceService& receiver,const Json& user,const Json& item,const Json& form)
        :receiver(receiver),user(user),item(item),form(form) {}
    virtual ~Command()=default;
    virtual std::string name() const=0;
    virtual Json before() const=0;
    virtual void execute()=0;
    virtual bool reversible() const {return true;}
    virtual void undo(const Json& previous) {receiver.restore(user,item,previous,name());}
};
class AssignTechnicianCommand : public Command {
public:
    using Command::Command;
    std::string name() const override {return "AssignTechnicianCommand";}
    Json before() const override {return {{"status",item["status"]},{"technician_id",item["technician_id"]}};}
    void execute() override {receiver.assign(user,item,integer(form,"tech"),false);}
};
class ReassignTechnicianCommand : public Command {
public:
    using Command::Command;
    std::string name() const override {return "ReassignTechnicianCommand";}
    Json before() const override {return {{"technician_id",item["technician_id"]}};}
    void execute() override {receiver.assign(user,item,integer(form,"tech"),true);}
};
class ChangePriorityCommand : public Command {
public:
    using Command::Command;
    std::string name() const override {return "ChangePriorityCommand";}
    Json before() const override {return {{"priority",item["priority"]}};}
    void execute() override {receiver.priority(user,item,str(form,"priority"));}
};
class UpdateRequestStatusCommand : public Command {
public:
    using Command::Command;
    std::string name() const override {return "UpdateRequestStatusCommand";}
    Json before() const override {return {{"status",item["status"]}};}
    bool reversible() const override {return str(form,"status")=="Under Review";}
    void execute() override {
        auto notes=trim(str(form,"note"));
        require(notes.size()<=4000,"Notes must be at most 4000 characters.");
        receiver.review(user,item,str(form,"status"),notes);
    }
};
inline std::unique_ptr<Command> command_for(const std::string& name,MaintenanceService& receiver,
        const Json& user,const Json& item,const Json& form) {
    if (name=="assign" || name=="AssignTechnicianCommand") return std::make_unique<AssignTechnicianCommand>(receiver,user,item,form);
    if (name=="reassign" || name=="ReassignTechnicianCommand") return std::make_unique<ReassignTechnicianCommand>(receiver,user,item,form);
    if (name=="priority" || name=="ChangePriorityCommand") return std::make_unique<ChangePriorityCommand>(receiver,user,item,form);
    if (name=="status" || name=="UpdateRequestStatusCommand") return std::make_unique<UpdateRequestStatusCommand>(receiver,user,item,form);
    throw HttpError(400,"Choose a valid administrative action.");
}
class CommandManager {
    MaintenanceService& receiver;
public:
    explicit CommandManager(MaintenanceService& receiver):receiver(receiver) {}
    void execute(const Json& user,const Json& item,Command& command) {
        MaintenanceService::role(user,"admin");
        command.execute();
        const auto current=receiver.find(integer(item,"id"));
        receiver.db.write(R"(INSERT INTO command_record(incident_id,actor_id,operation,before,version,reversible,created)
            VALUES(?,?,?,?,?,?,datetime('now')))",{item["id"],user["id"],command.name(),command.before(),current["version"],command.reversible()});
    }
    void undo(const Json& user,const Json& item,int id) {
        MaintenanceService::role(user,"admin");
        const auto record=receiver.db.one("SELECT * FROM command_record WHERE id=? AND incident_id=?",{id,item["id"]});
        require(!record.is_null(),"Command not found.",404);
        require(flag(record,"reversible") && record["undone_at"].is_null() && record["version"]==item["version"],
                "That operation can no longer be safely undone.",409);
        const Json form=Json::object();
        command_for(str(record,"operation"),receiver,user,item,form)->undo(Json::parse(str(record,"before")));
        receiver.db.write("UPDATE command_record SET undone_by=?,undone_at=datetime('now') WHERE id=?",{user["id"],id});
    }
};
