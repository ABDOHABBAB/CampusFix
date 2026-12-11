CREATE TABLE activity (
	id INTEGER NOT NULL, 
	incident_id INTEGER NOT NULL, 
	actor_id INTEGER NOT NULL, 
	event VARCHAR(40) NOT NULL, 
	previous VARCHAR(20), 
	current VARCHAR(20) NOT NULL, 
	note TEXT NOT NULL, 
	created DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(incident_id) REFERENCES incident (id), 
	FOREIGN KEY(actor_id) REFERENCES user (id)
);
CREATE TABLE assignment_history (
	id INTEGER NOT NULL, 
	activity_id INTEGER NOT NULL, 
	previous_id INTEGER, 
	current_id INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (activity_id), 
	FOREIGN KEY(activity_id) REFERENCES activity (id), 
	FOREIGN KEY(previous_id) REFERENCES user (id), 
	FOREIGN KEY(current_id) REFERENCES user (id)
);
CREATE TABLE attachment (
	id INTEGER NOT NULL, 
	incident_id INTEGER NOT NULL, 
	uploader_id INTEGER NOT NULL, 
	image BLOB NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(incident_id) REFERENCES incident (id), 
	FOREIGN KEY(uploader_id) REFERENCES user (id)
);
CREATE TABLE building (
	id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);
CREATE TABLE command_record (
	id INTEGER NOT NULL, 
	incident_id INTEGER NOT NULL, 
	actor_id INTEGER NOT NULL, 
	operation VARCHAR(40) NOT NULL, 
	"before" JSON NOT NULL, 
	version INTEGER NOT NULL, 
	reversible BOOLEAN NOT NULL, 
	created DATETIME NOT NULL, 
	undone_by INTEGER, 
	undone_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(incident_id) REFERENCES incident (id), 
	FOREIGN KEY(actor_id) REFERENCES user (id), 
	FOREIGN KEY(undone_by) REFERENCES user (id)
);
CREATE TABLE feedback (
	incident_id INTEGER NOT NULL, 
	rating INTEGER NOT NULL, 
	note TEXT NOT NULL, 
	PRIMARY KEY (incident_id), 
	CHECK (rating between 1 and 5), 
	FOREIGN KEY(incident_id) REFERENCES incident (id)
);
CREATE TABLE incident (
	id INTEGER NOT NULL, 
	tracking VARCHAR(40) NOT NULL, 
	title VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	category VARCHAR(20) NOT NULL, 
	room_id INTEGER NOT NULL, 
	reporter_id INTEGER NOT NULL, 
	technician_id INTEGER, 
	primary_id INTEGER, 
	status VARCHAR(20) NOT NULL, 
	priority VARCHAR(10) NOT NULL, 
	created DATETIME NOT NULL, 
	accepted_at DATETIME, 
	resolved_at DATETIME, 
	resolution TEXT, 
	safety BOOLEAN NOT NULL, 
	impact INTEGER NOT NULL, 
	teaching BOOLEAN NOT NULL, 
	unusable BOOLEAN NOT NULL, 
	urgency BOOLEAN NOT NULL, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (tracking), 
	FOREIGN KEY(room_id) REFERENCES room (id), 
	FOREIGN KEY(reporter_id) REFERENCES user (id), 
	FOREIGN KEY(technician_id) REFERENCES user (id), 
	FOREIGN KEY(primary_id) REFERENCES incident (id)
);
CREATE TABLE notification (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	activity_id INTEGER NOT NULL, 
	read_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, activity_id), 
	FOREIGN KEY(user_id) REFERENCES user (id), 
	FOREIGN KEY(activity_id) REFERENCES activity (id)
);
CREATE TABLE request_details (
	incident_id INTEGER NOT NULL, 
	"values" JSON NOT NULL, 
	PRIMARY KEY (incident_id), 
	FOREIGN KEY(incident_id) REFERENCES incident (id)
);
CREATE TABLE room (
	id INTEGER NOT NULL, 
	building_id INTEGER NOT NULL, 
	floor VARCHAR(30) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (building_id, floor, name), 
	FOREIGN KEY(building_id) REFERENCES building (id)
);
CREATE TABLE setting (
	"key" VARCHAR(40) NOT NULL, 
	value VARCHAR(80) NOT NULL, 
	PRIMARY KEY ("key")
);
CREATE TABLE specialization (
	technician_id INTEGER NOT NULL, 
	category VARCHAR(20) NOT NULL, 
	PRIMARY KEY (technician_id, category), 
	FOREIGN KEY(technician_id) REFERENCES technician_profile (user_id)
);
CREATE TABLE technician_profile (
	user_id INTEGER NOT NULL, 
	available BOOLEAN NOT NULL, 
	available_since DATETIME NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES user (id)
);
CREATE TABLE user (
	id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	role VARCHAR(16) NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (role in ('reporter','technician','admin')), 
	UNIQUE (email)
);
CREATE INDEX ix_incident_primary_id ON incident (primary_id);
CREATE INDEX ix_incident_category ON incident (category);
CREATE INDEX ix_incident_status ON incident (status);
CREATE INDEX ix_incident_technician_id ON incident (technician_id);
CREATE INDEX ix_incident_created ON incident (created);
CREATE INDEX ix_incident_reporter_id ON incident (reporter_id);
CREATE INDEX ix_attachment_incident_id ON attachment (incident_id);
CREATE INDEX ix_activity_incident_id ON activity (incident_id);
CREATE INDEX ix_command_record_incident_id ON command_record (incident_id);
CREATE INDEX ix_notification_user_id ON notification (user_id);
