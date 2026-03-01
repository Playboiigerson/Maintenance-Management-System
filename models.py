from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import enum

db = SQLAlchemy()

class UserRole(enum.Enum):
    STUDENT = "student"
    STAFF = "staff"
    MAINTENANCE_TECH = "maintenance_tech"
    SUPERVISOR = "supervisor"
    ADMIN = "admin"

class Campus(enum.Enum):
    CAMPUS_A = "Main Campus"
    CAMPUS_B = "North Campus"
    CAMPUS_C = "Campus C"

class Priority(enum.Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    URGENT = "Urgent"

class Status(enum.Enum):
    PENDING = "Pending"
    ASSIGNED = "Assigned"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    full_name = db.Column(db.String(100))
    role = db.Column(db.Enum(UserRole), nullable=False)
    campus = db.Column(db.Enum(Campus), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def get_id(self):
        return str(self.id)

class MaintenanceRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(200), nullable=False)
    campus = db.Column(db.Enum(Campus), nullable=False)
    priority = db.Column(db.Enum(Priority), default=Priority.MEDIUM)
    status = db.Column(db.Enum(Status), default=Status.PENDING)
    requester_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    assigned_tech_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Update relationships to avoid conflicts
    requester = db.relationship('User', foreign_keys=[requester_id], backref=db.backref('requests_made', lazy='dynamic'))
    technician = db.relationship('User', foreign_keys=[assigned_tech_id], backref=db.backref('assigned_tasks', lazy='dynamic'))

class WorkOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    maintenance_request_id = db.Column(db.Integer, db.ForeignKey('maintenance_request.id'), nullable=False)
    assigned_tech_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    scheduled_date = db.Column(db.DateTime, nullable=False)
    estimated_hours = db.Column(db.Float, nullable=False)
    actual_hours = db.Column(db.Float)
    cost = db.Column(db.Float)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    maintenance_request = db.relationship('MaintenanceRequest', backref='work_orders')
    assigned_tech = db.relationship('User', backref='assigned_work_orders')

class Equipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    serial_number = db.Column(db.String(100), unique=True)
    location = db.Column(db.String(200), nullable=False)
    campus = db.Column(db.Enum(Campus), nullable=False)
    maintenance_schedule = db.Column(db.String(100))
    last_maintenance = db.Column(db.DateTime)
    next_maintenance = db.Column(db.DateTime)
    status = db.Column(db.String(50), default='Operational')

# Add Event model for calendar functionality
class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_name = db.Column(db.String(200), nullable=False)
    venue = db.Column(db.String(200), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    event_time = db.Column(db.Time, nullable=False)
    organizer = db.Column(db.String(100), nullable=False)
    contact_info = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    pre_event_checklist = db.Column(db.Text)
    post_event_checklist = db.Column(db.Text)
    pre_event_completed = db.Column(db.Boolean, default=False)
    post_event_completed = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    creator = db.relationship('User', backref='events')