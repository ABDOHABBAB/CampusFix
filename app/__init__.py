import os
from pathlib import Path
from secrets import token_hex

from flask import Flask, render_template
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app.models import User, db
from app.patterns.observer import (
    ActivityHistoryObserver, AdministratorNotificationObserver, MaintenanceEventPublisher,
    ReporterNotificationObserver, TechnicianNotificationObserver,
)
from app.services import MaintenanceService


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(SQLALCHEMY_DATABASE_URI=os.environ.get("CAMPUSFIX_DATABASE", "sqlite:///campusfix.sqlite3"),
                      MAX_CONTENT_LENGTH=6 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax")
    app.config.update(config or {})
    if not app.config.get("SECRET_KEY"):
        secret = os.environ.get("CAMPUSFIX_SECRET_KEY")
        if not secret:
            directory = Path(app.instance_path)
            directory.mkdir(exist_ok=True)
            key_file = directory / "session.key"
            try:
                with key_file.open("x", encoding="ascii") as stream:
                    stream.write(token_hex(32))
            except FileExistsError:
                pass
            secret = key_file.read_text(encoding="ascii")
        app.config["SECRET_KEY"] = secret
    db.init_app(app)
    CSRFProtect(app)
    login = LoginManager(app)
    login.login_view = "web.login"
    login.user_loader(lambda user_id: db.session.get(User, int(user_id)))
    publisher = MaintenanceEventPublisher()
    for observer in (ActivityHistoryObserver(), ReporterNotificationObserver(), TechnicianNotificationObserver(),
                     AdministratorNotificationObserver()):
        publisher.register_observer(observer)
    app.extensions["maintenance"] = MaintenanceService(publisher)

    from app.routes import web
    from app.seed import create_admin, seed_demo

    app.register_blueprint(web)
    app.cli.command("init-db")(db.create_all)
    app.cli.add_command(seed_demo)
    app.cli.add_command(create_admin)
    for code in (400, 403, 404, 413):
        app.register_error_handler(code, lambda error: (
            render_template("error.html", message=error.description, code=error.code), error.code
        ))
    return app
