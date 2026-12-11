from datetime import timedelta
from pathlib import Path

import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from app.models import Building, Room, Specialization, TechnicianProfile, User, db, now
from app.patterns.command import AssignTechnicianCommand, CommandManager, UpdateRequestStatusCommand


@click.command("seed-demo")
@click.option("--reset", is_flag=True, help="Reset only an isolated SQLite demo database.")
@with_appcontext
def seed_demo(reset):
    database = db.engine.url.database
    if not database or Path(database).resolve() != Path(current_app.instance_path, "campusfix-demo.sqlite3").resolve():
        if current_app.testing and database and Path(database).name == "campusfix-demo.sqlite3":
            pass
        else:
            raise click.ClickException("Set CAMPUSFIX_DATABASE=sqlite:///campusfix-demo.sqlite3 before seeding.")
    if reset:
        db.drop_all()
    db.create_all()
    if db.session.scalar(select(User.id).limit(1)):
        click.echo("Demo database already contains accounts.")
        return

    def account(name, email, password, role, categories=(), days=1, available=True):
        user = User(name=name, email=email + "@campusfix.demo", role=role)
        user.set_password(password)
        if categories:
            user.profile = TechnicianProfile(available=available, available_since=now()-timedelta(days=days),
                                             specialties=[Specialization(category=c) for c in categories])
        db.session.add(user)
        return user

    admin = account("Maya Hassan", "admin", "Admin123!", "admin")
    reporter = account("Nour Ahmed", "student", "Student123!", "reporter")
    other = account("Omar Adel", "omar", "Student123!", "reporter")
    technician = account("Samir Ali", "technician", "Tech123!", "technician", ("it", "electrical"), 10)
    alternate = account("Lina Farid", "lina", "Tech123!", "technician", ("it", "facilities"), 1)
    mechanical = account("Tarek Amin", "tarek", "Tech123!", "technician", ("hvac", "plumbing"), 4)
    account("Salma Hany", "salma", "Tech123!", "technician", ("it",), 14, False)
    north = Building(name="North Academic Hall")
    science = Building(name="Science and Technology Center")
    commons = Building(name="Campus Commons")
    lecture = Room(building=north, floor="1", name="Lecture Hall 101")
    corridor = Room(building=north, floor="2", name="East Corridor")
    lab = Room(building=science, floor="2", name="Computer Lab 204")
    classroom = Room(building=science, floor="1", name="Classroom 105")
    washroom = Room(building=commons, floor="G", name="West Washroom")
    db.session.add_all([lecture, corridor, lab, classroom, washroom])
    db.session.flush()
    receiver = current_app.extensions["maintenance"]
    manager = CommandManager()

    def report(title, description, category, location, age, owner=reporter, **fields):
        item = receiver.submit(owner, dict(title=title, description=description, category=category,
                                           room=str(location.id), **fields))
        item.created = now() - timedelta(hours=age)
        return item

    def assign(item, worker):
        manager.execute(UpdateRequestStatusCommand(receiver, item, admin, "Under Review"))
        manager.execute(AssignTechnicianCommand(receiver, item, admin, worker.id))

    report("Projector shows no image", "The classroom projector powers on but shows no image over HDMI.",
           "it", lecture, 8, device="Ceiling projector", failure="Equipment", users="45", teaching="yes")
    report("Projector shows no picture", "The classroom projector powers on but shows no image during lectures.",
           "it", lecture, 3, other, device="Projector", failure="Equipment", users="30", teaching="yes")
    issue = report("Lab network drops every few minutes", "Wired connections fail during programming sessions.",
                   "it", lab, 30, device="Lab Ethernet switch", failure="Connectivity", users="28", teaching="yes")
    assign(issue, technician)
    receiver.update(issue, technician, "accept", {})
    receiver.update(issue, technician, "start", {})
    outage = report("Corridor lights fail intermittently", "The east corridor lights flicker after sunset.",
                    "electrical", corridor, 53, equipment="LED fixtures", hazard="No", multiple="No")
    assign(outage, technician)
    report("Loose electrical cover with visible wiring", "A damaged outlet cover leaves wiring visible near the entrance.",
           "electrical", corridor, 6, equipment="Wall outlet", hazard="Yes", multiple="No")
    ac = report("Classroom air conditioner blows warm air", "The classroom has remained too warm to use comfortably.",
                "hvac", classroom, 110, unit="Split AC", symptom="Cooling", usable="No", teaching="yes")
    assign(ac, mechanical)
    leak = report("Water leaking under washroom sink", "Water pools on the floor beneath the left basin.",
                  "plumbing", washroom, 160, fault="Leak", severity="Major", damage="Yes")
    assign(leak, mechanical)
    receiver.update(leak, mechanical, "accept", {})
    receiver.update(leak, mechanical, "start", {})
    receiver.update(leak, mechanical, "resolve", {"note": "Replaced a worn trap gasket and checked for leaks."})
    receiver.update(leak, reporter, "close", {})
    furniture = report("Loose tabletop in lecture hall", "One desk top shifts when pressure is applied.",
                       "facilities", lecture, 75, fixture="Desk", damage_detail="Loose fixing screws", prevents_use="Yes")
    assign(furniture, alternate)
    receiver.update(furniture, alternate, "accept", {})
    receiver.update(furniture, alternate, "start", {})
    receiver.update(furniture, alternate, "resolve", {"note": "Replaced fixings and checked stability."})
    db.session.commit()
    click.echo("Seeded isolated CampusFix demo data.")


@click.command("create-admin")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option(confirmation_prompt=True)
@with_appcontext
def create_admin(name, email, password):
    from app.routes import credentials

    try:
        user = credentials(dict(name=name, email=email, password=password), "admin")
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    if db.session.scalar(select(User.id).where(User.email == user.email)):
        raise click.ClickException("That email address is already registered.")
    db.session.add(user)
    db.session.commit()
    click.echo("Administrator created.")
