#pragma once
#include "core.hpp"
#include <map>
#include <set>

inline const std::vector<std::string> categories = {"electrical", "it", "hvac", "plumbing", "facilities"};
inline const std::vector<std::string> priorities = {"Low", "Medium", "High", "Critical"};
inline const std::vector<std::string> yes_no = {"Yes", "No"};
inline bool terminal(const std::string& status) {
    return status == "Closed" || status == "Duplicate" || status == "Rejected";
}
inline bool pre_assignment(const std::string& status) {
    return status == "Submitted" || status == "Under Review" || status == "Reopened";
}

class MaintenanceRequest {
public:
    virtual ~MaintenanceRequest() = default;
    virtual std::string category() const = 0;
    virtual Json validate(const Json& form) const = 0;
    virtual void factors(const Json& details, Json& item) const = 0;
};
class ElectricalRequest : public MaintenanceRequest {
    std::string category() const override { return "electrical"; }
    Json validate(const Json& f) const override {
        return {{"equipment",field(f,"equipment","Electrical equipment",240)},{"hazard",option(f,"hazard",yes_no)},
                {"multiple",option(f,"multiple",yes_no)}};
    }
    void factors(const Json& d, Json& i) const override { i["safety"]=d["hazard"]=="Yes"; i["impact"]=d["multiple"]=="Yes"?20:0; }
};
class ITRequest : public MaintenanceRequest {
    std::string category() const override { return "it"; }
    Json validate(const Json& f) const override {
        const int users=integer(f,"users");
        require(users>=1 && users<=10000,"Affected users must be between 1 and 10000.");
        return {{"device",field(f,"device","Device or network",240)},{"failure",option(f,"failure",{"Connectivity","Equipment","Software"})},{"users",users}};
    }
    void factors(const Json& d, Json& i) const override { i["impact"]=d["users"]; }
};
class HVACRequest : public MaintenanceRequest {
    std::string category() const override { return "hvac"; }
    Json validate(const Json& f) const override {
        return {{"unit",field(f,"unit","HVAC equipment",240)},{"symptom",option(f,"symptom",{"Cooling","Heating","Leakage","Unusual noise"})},
                {"usable",option(f,"usable",yes_no)}};
    }
    void factors(const Json& d, Json& i) const override { i["unusable"]=d["usable"]=="No"; }
};
class PlumbingRequest : public MaintenanceRequest {
    std::string category() const override { return "plumbing"; }
    Json validate(const Json& f) const override {
        const auto fault=option(f,"fault",{"Leak","Blockage","Water supply","Drainage"});
        const auto severity=option(f,"severity",{"None","Minor","Major"});
        require(fault!="Leak" || severity!="None","Select a severity for the reported leak.");
        return {{"fault",fault},{"severity",severity},{"damage",option(f,"damage",yes_no)}};
    }
    void factors(const Json& d, Json& i) const override { i["urgency"]=d["severity"]=="Major" || d["damage"]=="Yes"; }
};
class FacilitiesRequest : public MaintenanceRequest {
    std::string category() const override { return "facilities"; }
    Json validate(const Json& f) const override {
        return {{"fixture",field(f,"fixture","Furniture or facility",240)},{"damage_detail",field(f,"damage_detail","Damage details",240)},
                {"prevents_use",option(f,"prevents_use",yes_no)}};
    }
    void factors(const Json& d, Json& i) const override { i["unusable"]=d["prevents_use"]=="Yes"; }
};
class MaintenanceRequestCreator {
public:
    virtual ~MaintenanceRequestCreator() = default;
    virtual std::unique_ptr<MaintenanceRequest> factory_method() const = 0;
    Json classify(const Json& form) const {
        const auto product = factory_method();
        Json item={{"category",product->category()},{"details",product->validate(form)},{"safety",false},
                   {"impact",0},{"unusable",false},{"urgency",str(form,"urgent")=="yes"}};
        product->factors(item["details"],item);
        if (str(form,"urgent")=="yes") item["urgency"]=true;
        return item;
    }
    Json create(const Json& form) const {
        auto item=classify(form);
        item["title"]=field(form,"title","Title",120);
        item["description"]=field(form,"description","Description",4000);
        item["teaching"]=str(form,"teaching")=="yes";
        item["tracking"]="CF-"+random_token(16);
        item["age"]=0.0;
        return item;
    }
};
class ElectricalRequestCreator : public MaintenanceRequestCreator {
    std::unique_ptr<MaintenanceRequest> factory_method() const override { return std::make_unique<ElectricalRequest>(); }
};
class ITRequestCreator : public MaintenanceRequestCreator {
    std::unique_ptr<MaintenanceRequest> factory_method() const override { return std::make_unique<ITRequest>(); }
};
class HVACRequestCreator : public MaintenanceRequestCreator {
    std::unique_ptr<MaintenanceRequest> factory_method() const override { return std::make_unique<HVACRequest>(); }
};
class PlumbingRequestCreator : public MaintenanceRequestCreator {
    std::unique_ptr<MaintenanceRequest> factory_method() const override { return std::make_unique<PlumbingRequest>(); }
};
class FacilitiesRequestCreator : public MaintenanceRequestCreator {
    std::unique_ptr<MaintenanceRequest> factory_method() const override { return std::make_unique<FacilitiesRequest>(); }
};
inline const MaintenanceRequestCreator& creator_for(const Json& form) {
    static const ElectricalRequestCreator electrical;
    static const ITRequestCreator it;
    static const HVACRequestCreator hvac;
    static const PlumbingRequestCreator plumbing;
    static const FacilitiesRequestCreator facilities;
    static const std::map<std::string,const MaintenanceRequestCreator*> registry={
        {"electrical",&electrical},{"it",&it},{"hvac",&hvac},{"plumbing",&plumbing},{"facilities",&facilities}};
    return *registry.at(option(form,"category",categories));
}
inline bool flag(const Json& item, const std::string& key) {
    return item.contains(key) && (item[key]==true || integer(item,key)!=0);
}
using Score = std::pair<double,std::string>;
class PrioritizationStrategy {
public:
    virtual ~PrioritizationStrategy() = default;
    virtual Score score(const Json& item) const = 0;
};
class SafetyFirstStrategy : public PrioritizationStrategy {
    Score score(const Json& i) const override {
        return {7*flag(i,"urgency")+4*flag(i,"unusable")+std::min(integer(i,"impact"),50)/10.0,
                "Urgency, unusable facilities, and affected people"};
    }
};
class TeachingImpactStrategy : public PrioritizationStrategy {
    Score score(const Json& i) const override {
        return {8*flag(i,"teaching")+5*flag(i,"unusable")+std::min(integer(i,"impact"),50)/10.0+flag(i,"urgency"),
                "Teaching disruption, usability, and affected people"};
    }
};
class WaitingTimeStrategy : public PrioritizationStrategy {
    Score score(const Json& i) const override {
        return {std::clamp(i.value("age",0.0)/6,0.0,12.0)+2*flag(i,"urgency")+flag(i,"unusable"),
                "Waiting time, urgency, and usability"};
    }
};
inline const PrioritizationStrategy& priority_policy(const std::string& name) {
    static const SafetyFirstStrategy safety;
    static const TeachingImpactStrategy teaching;
    static const WaitingTimeStrategy waiting;
    if (name=="Teaching impact") return teaching;
    if (name=="Waiting time") return waiting;
    return safety;
}
class RequestPrioritizer {
    const PrioritizationStrategy& strategy;
public:
    explicit RequestPrioritizer(const PrioritizationStrategy& strategy) : strategy(strategy) {}
    Json recommend(const Json& item) const {
        if (flag(item,"safety")) return {{"level","Critical"},{"score",100.0},{"reason","Suspected hazard requires immediate safety review"}};
        const auto [score,reason]=strategy.score(item);
        return {{"level",score>=7?"High":score>=3?"Medium":"Low"},{"score",score},{"reason",reason}};
    }
};
class AssignmentStrategy {
public:
    virtual ~AssignmentStrategy()=default;
    virtual Score score(const Json& candidate) const=0;
};
class LeastWorkloadStrategy : public AssignmentStrategy {
    Score score(const Json& c) const override {
        return {integer(c,"active"),std::to_string(integer(c,"active"))+" active jobs"};
    }
};
class LongestAvailableStrategy : public AssignmentStrategy {
    Score score(const Json& c) const override {
        return {-c.value("days",0.0),"Available for "+std::to_string(static_cast<int>(c.value("days",0.0)))+" days"};
    }
};
class BalancedAssignmentStrategy : public AssignmentStrategy {
    Score score(const Json& c) const override {
        const double days=c.value("days",0.0);
        return {3*integer(c,"active")-std::min(days,7.0),std::to_string(integer(c,"active"))+" active jobs and "+
                std::to_string(static_cast<int>(days))+" days available"};
    }
};
inline const AssignmentStrategy& assignment_policy(const std::string& name) {
    static const LeastWorkloadStrategy least;
    static const LongestAvailableStrategy longest;
    static const BalancedAssignmentStrategy balanced;
    if (name=="Longest available") return longest;
    if (name=="Balanced") return balanced;
    return least;
}
class TechnicianAssignmentContext {
    const AssignmentStrategy& strategy;
public:
    explicit TechnicianAssignmentContext(const AssignmentStrategy& strategy) : strategy(strategy) {}
    Json recommend(Database& db, const Json& item) const {
        auto candidates=db.query(R"(SELECT u.id,u.name,
            MAX(0.0,julianday('now')-julianday(t.available_since)) AS days,
            (SELECT COUNT(*) FROM incident i WHERE i.technician_id=u.id AND i.status IN ('Assigned','In Progress')) AS active,
            (SELECT COUNT(*) FROM incident i WHERE i.technician_id=u.id AND i.status IN ('Resolved','Closed')) AS completed
            FROM user u JOIN technician_profile t ON u.id=t.user_id JOIN specialization s ON s.technician_id=t.user_id
            WHERE u.role='technician' AND t.available=1 AND s.category=?)",{item["category"]});
        for (auto& c:candidates) {
            auto [score,reason]=strategy.score(c);
            c["score"]=score;
            c["reason"]=reason;
        }
        std::sort(candidates.begin(),candidates.end(),[](const Json& a,const Json& b) {
            return std::tuple{a["score"].get<double>(),integer(a,"id")}<std::tuple{b["score"].get<double>(),integer(b,"id")};
        });
        return candidates;
    }
};

struct MaintenanceEvent {
    Json incident;
    Json previous;
    int actor;
    std::string event, note;
    int activity=0;
};
class Observer {
public:
    virtual ~Observer()=default;
    virtual void update(Database& db, MaintenanceEvent& event) const=0;
};
class Subject {
public:
    virtual ~Subject()=default;
    virtual void register_observer(const Observer& observer)=0;
    virtual void remove_observer(const Observer& observer)=0;
    virtual void notify_observers(Database& db, MaintenanceEvent event) const=0;
};
class MaintenanceEventPublisher : public Subject {
    std::vector<const Observer*> observers;
public:
    void register_observer(const Observer& o) override {
        if (std::find(observers.begin(),observers.end(),&o)==observers.end()) observers.push_back(&o);
    }
    void remove_observer(const Observer& o) override { std::erase(observers,&o); }
    void notify_observers(Database& db, MaintenanceEvent e) const override {
        for (const auto* observer:observers) observer->update(db,e);
    }
};
inline void notify(Database& db,const MaintenanceEvent& event,int recipient) {
    if (recipient) db.write("INSERT OR IGNORE INTO notification(user_id,activity_id) VALUES(?,?)",{recipient,event.activity});
}
class ActivityHistoryObserver : public Observer {
    void update(Database& db,MaintenanceEvent& e) const override {
        e.activity=db.write("INSERT INTO activity(incident_id,actor_id,event,previous,current,note,created) VALUES(?,?,?,?,?,?,datetime('now'))",
            {e.incident["id"],e.actor,e.event,e.previous.is_null()?Json{}:e.previous["status"],e.incident["status"],e.note});
        const auto old=e.previous.is_null()?Json{}:e.previous["technician_id"];
        if (old!=e.incident["technician_id"]) db.write("INSERT INTO assignment_history(activity_id,previous_id,current_id) VALUES(?,?,?)",
            {e.activity,old,e.incident["technician_id"]});
    }
};
class ReporterNotificationObserver : public Observer {
    void update(Database& db,MaintenanceEvent& e) const override {
        notify(db,e,integer(e.incident,"reporter_id"));
        for (const auto& duplicate:db.query("SELECT reporter_id FROM incident WHERE primary_id=?",{e.incident["id"]}))
            notify(db,e,integer(duplicate,"reporter_id"));
    }
};
class TechnicianNotificationObserver : public Observer {
    void update(Database& db,MaintenanceEvent& e) const override {
        notify(db,e,integer(e.incident,"technician_id"));
        if (!e.previous.is_null()) notify(db,e,integer(e.previous,"technician_id"));
    }
};
class AdministratorNotificationObserver : public Observer {
    void update(Database& db,MaintenanceEvent& e) const override {
        if (e.event=="RequestSubmitted" || e.event=="RequestReopened")
            for (const auto& admin:db.query("SELECT id FROM user WHERE role='admin'")) notify(db,e,integer(admin,"id"));
    }
};
