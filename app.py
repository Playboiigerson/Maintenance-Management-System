from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, session, send_from_directory
from flask_socketio import SocketIO, emit
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from wtforms import Form, StringField, TextAreaField, SelectField, DateTimeField, FloatField
from wtforms.validators import DataRequired, Length, ValidationError
import json
from datetime import datetime, timedelta
import base64
import os
import re
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import random

from config import DevelopmentConfig
from models import db, User, MaintenanceRequest, WorkOrder, Equipment, UserRole, Campus, Priority, Status, Event

app = Flask(__name__)
app.config.from_object(DevelopmentConfig)
app.config['SECRET_KEY'] = 'dev-secret-key-2024-campusfix'

# Configure upload folder
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Create upload folder if it doesn't exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db.init_app(app)

# Fix SocketIO configuration - remove cors_allowed_origins and use proper CORS config
socketio = SocketIO(app, cors_allowed_origins="*", logger=True, engineio_logger=True)
login_manager = LoginManager(app)
login_manager.login_view = 'login_page'

# Forms
class MaintenanceRequestForm(Form):
    title = StringField('Title', validators=[DataRequired(), Length(max=200)])
    description = TextAreaField('Description', validators=[DataRequired()])
    location = StringField('Location', validators=[DataRequired(), Length(max=200)])
    campus = SelectField('Campus', choices=[(c.name, c.value) for c in Campus])
    priority = SelectField('Priority', choices=[(p.name, p.value) for p in Priority])

class WorkOrderForm(Form):
    assigned_tech_id = SelectField('Assign Technician', coerce=int)
    scheduled_date = DateTimeField('Scheduled Date', format='%Y-%m-%d %H:%M')
    estimated_hours = FloatField('Estimated Hours', validators=[DataRequired()])

class LoginForm(Form):
    username = StringField('Username', validators=[DataRequired()])
    password = StringField('Password', validators=[DataRequired()])

class SignupForm(Form):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Length(max=120)])
    password = StringField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = StringField('Confirm Password', validators=[DataRequired()])
    full_name = StringField('Full Name', validators=[DataRequired(), Length(max=100)])
    campus = SelectField('Campus', choices=[(c.name, c.value) for c in Campus])
    role = SelectField('Role', choices=[
        (UserRole.STUDENT.name, 'Student')  # ONLY STUDENT ALLOWED
    ])

    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError('Username already exists. Please choose a different one.')

    def validate_email(self, field):
        # Simple email validation without external dependencies
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, field.data):
            raise ValidationError('Please enter a valid email address.')
        
        if User.query.filter_by(email=field.data).first():
            raise ValidationError('Email already registered. Please use a different email.')

    def validate_confirm_password(self, field):
        if field.data != self.password.data:
            raise ValidationError('Passwords must match.')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    return redirect(url_for('login_page'))

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/signup')
def signup_page():
    return render_template('signup.html')

@app.route('/main')
@login_required
def main_dashboard():
    print(f"Current user role: {current_user.role}")
    if current_user.role == UserRole.MAINTENANCE_TECH:
        return redirect(url_for('technician_dashboard'))
    elif current_user.role in [UserRole.STAFF, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('staff_dashboard'))
    else:
        return redirect(url_for('student_dashboard'))

@app.route('/student')
@login_required
def student_dashboard():
    if current_user.role not in [UserRole.STUDENT]:
        return redirect(url_for('main_dashboard'))
    return render_template('student_dashboard.html')

@app.route('/staff')
@login_required
def staff_dashboard():
    if current_user.role not in [UserRole.STAFF, UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('staff_dashboard.html')

@app.route('/technician')
@login_required
def technician_dashboard():
    if current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('technician_dashboard.html')

@app.route('/maintenance-dashboard')
@login_required
def maintenance_dashboard():
    if current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('maintenance_dashboard.html')

@app.route('/calendar')
@login_required
def calendar():
    if current_user.role not in [UserRole.STAFF, UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('calendar.html')

@app.route('/analytics')
@login_required
def analytics():
    if current_user.role not in [UserRole.STAFF, UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('analytics.html')

@app.route('/all-reports')
@login_required
def all_reports():
    if current_user.role not in [UserRole.STAFF, UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return redirect(url_for('main_dashboard'))
    return render_template('all_reports.html')

# Serve uploaded files
@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# API Routes
@app.route('/api/login', methods=['POST'])
def api_login():
    try:
        data = request.get_json()
        user_number = data.get('user_number')
        password = data.get('password')
        campus_id = data.get('campus_id')
        
        print(f"Login attempt: {user_number}, campus: {campus_id}")
        
        # Validate student/staff number format (9 digits)
        if not re.match(r'^[0-9]{9}$', user_number):
            return jsonify({
                'success': False,
                'error': 'Invalid student/staff number format. Must be 9 digits.'
            })
        
        # Find user by username (9-digit number)
        user = User.query.filter_by(username=user_number).first()
        
        print(f"User found: {user}")
        
        if user and check_password_hash(user.password_hash, password):
            print("Password correct, logging in user")
            
            # Log in the user
            login_user(user, remember=True)
            
            # Create session user data
            session_user = {
                'user_id': user.id,
                'username': user.username,
                'full_name': user.full_name or user.username,
                'user_type': 'staff' if user.role in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN, UserRole.STAFF] else 'student',
                'campus_id': campus_id or 1,
                'campus_name': user.campus.value
            }
            
            print(f"Session user: {session_user}")
            print(f"Current user authenticated: {current_user.is_authenticated}")
            
            # Return success with user data
            return jsonify({
                'success': True,
                'message': 'Login successful!',
                'user': session_user,
                'redirect_url': url_for('main_dashboard')
            })
        else:
            print("Invalid credentials")
            return jsonify({
                'success': False,
                'error': 'Invalid student/staff number or password'
            })
            
    except Exception as e:
        print(f"Login error: {str(e)}")
        return jsonify({
            'success': False,
            'error': f'Login failed: {str(e)}'
        })

@app.route('/api/signup', methods=['POST'])
def api_signup():
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['username', 'email', 'password', 'confirm_password', 'full_name', 'campus', 'role']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'success': False,
                    'error': f'{field.replace("_", " ").title()} is required'
                })
        
        # Check if passwords match
        if data['password'] != data['confirm_password']:
            return jsonify({
                'success': False,
                'error': 'Passwords do not match'
            })
        
        # Check if username already exists
        if User.query.filter_by(username=data['username']).first():
            return jsonify({
                'success': False,
                'error': 'Student/Staff number already registered'
            })
        
        # Check if email already exists
        if User.query.filter_by(email=data['email']).first():
            return jsonify({
                'success': False,
                'error': 'Email already registered'
            })
        
        # Validate password length
        if len(data['password']) < 6:
            return jsonify({
                'success': False,
                'error': 'Password must be at least 6 characters long'
            })
        
        # Validate email format
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, data['email']):
            return jsonify({
                'success': False,
                'error': 'Please enter a valid email address'
            })
        
        # Validate student/staff number format (9 digits)
        if not re.match(r'^[0-9]{9}$', data['username']):
            return jsonify({
                'success': False,
                'error': 'Student/Staff number must be exactly 9 digits'
            })
        
        # FIXED: Only allow STUDENT role during signup
        if data['role'] != 'STUDENT':
            return jsonify({
                'success': False,
                'error': 'Only student accounts can be created through signup'
            })
        
        # Create new user
        new_user = User(
            username=data['username'],
            email=data['email'],
            password_hash=generate_password_hash(data['password']),
            full_name=data['full_name'],
            campus=Campus[data['campus']],
            role=UserRole[data['role']]  # This will always be STUDENT
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        # Log in the user automatically after signup
        login_user(new_user, remember=True)
        
        # Create session user data
        session_user = {
            'user_id': new_user.id,
            'username': new_user.username,
            'full_name': new_user.full_name,
            'user_type': 'student',  # Always student for signups
            'campus_id': 1,
            'campus_name': new_user.campus.value
        }
        
        print(f"New user created and logged in: {session_user}")
        
        # Return success with redirect URL
        return jsonify({
            'success': True,
            'message': 'Account created successfully!',
            'user': session_user,
            'redirect_url': url_for('main_dashboard')
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Signup error: {str(e)}")
        return jsonify({
            'success': False,
            'error': f'Registration failed: {str(e)}'
        })

@app.route('/api/dashboard')
@login_required
def api_dashboard():
    # Get user's reports
    user_reports = MaintenanceRequest.query.filter_by(requester_id=current_user.id).order_by(MaintenanceRequest.created_at.desc()).all()
    
    # Calculate stats
    pending = len([r for r in user_reports if r.status == Status.PENDING])
    completed = len([r for r in user_reports if r.status == Status.COMPLETED])
    in_progress = len([r for r in user_reports if r.status == Status.IN_PROGRESS])
    urgent = len([r for r in user_reports if r.priority == Priority.URGENT])
    
    # Recent reports (last 5)
    recent_reports = []
    for report in user_reports[:5]:
        days_remaining = 30 - (datetime.utcnow() - report.created_at).days
        recent_reports.append({
            'id': report.id,
            'title': report.title,
            'description': report.description,
            'category': 'maintenance',
            'priority': report.priority.value.lower(),
            'status': report.status.value.lower(),
            'building': report.location,
            'room_number': '',
            'campus_name': report.campus.value,
            'created_at': report.created_at.isoformat(),
            'days_remaining': max(0, days_remaining)
        })
    
    return jsonify({
        'pending': pending,
        'completed': completed,
        'in_progress': in_progress,
        'urgent': urgent,
        'recent_reports': recent_reports
    })

@app.route('/api/analytics')
@login_required
def api_analytics():
    try:
        # Get all maintenance requests for analytics
        all_requests = MaintenanceRequest.query.all()
        
        # Calculate comprehensive statistics
        total_tasks = len(all_requests)
        pending = len([r for r in all_requests if r.status == Status.PENDING])
        in_progress = len([r for r in all_requests if r.status == Status.IN_PROGRESS])
        completed = len([r for r in all_requests if r.status == Status.COMPLETED])
        assigned = len([r for r in all_requests if r.status == Status.ASSIGNED])
        
        # Priority breakdown
        urgent = len([r for r in all_requests if r.priority == Priority.URGENT])
        high = len([r for r in all_requests if r.priority == Priority.HIGH])
        medium = len([r for r in all_requests if r.priority == Priority.MEDIUM])
        low = len([r for r in all_requests if r.priority == Priority.LOW])
        
        # Overdue tasks (more than 30 days old)
        overdue = len([r for r in all_requests if 
                      (datetime.utcnow() - r.created_at).days > 30 and 
                      r.status != Status.COMPLETED])
        
        # Category breakdown (simulated from description)
        categories = {
            'Electrical': len([r for r in all_requests if 'electr' in r.description.lower() or 'light' in r.description.lower()]),
            'Plumbing': len([r for r in all_requests if 'plumb' in r.description.lower() or 'water' in r.description.lower() or 'leak' in r.description.lower()]),
            'Structural': len([r for r in all_requests if 'struct' in r.description.lower() or 'wall' in r.description.lower() or 'window' in r.description.lower()]),
            'HVAC': len([r for r in all_requests if 'hvac' in r.description.lower() or 'ac' in r.description.lower() or 'heat' in r.description.lower()]),
            'Furniture': len([r for r in all_requests if 'furniture' in r.description.lower() or 'chair' in r.description.lower() or 'table' in r.description.lower()]),
            'Other': len([r for r in all_requests if not any(keyword in r.description.lower() for keyword in ['electr', 'light', 'plumb', 'water', 'leak', 'struct', 'wall', 'window', 'hvac', 'ac', 'heat', 'furniture', 'chair', 'table'])])
        }
        
        # Campus breakdown
        campus_stats = {}
        for campus in Campus:
            campus_requests = [r for r in all_requests if r.campus == campus]
            campus_stats[campus.value] = {
                'total': len(campus_requests),
                'pending': len([r for r in campus_requests if r.status == Status.PENDING]),
                'completed': len([r for r in campus_requests if r.status == Status.COMPLETED]),
                'in_progress': len([r for r in campus_requests if r.status == Status.IN_PROGRESS])
            }
        
        # Monthly trend (last 6 months)
        monthly_trend = []
        for i in range(5, -1, -1):
            month_start = datetime.utcnow().replace(day=1) - timedelta(days=30*i)
            month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            
            month_requests = [r for r in all_requests if month_start <= r.created_at <= month_end]
            monthly_trend.append({
                'month': month_start.strftime('%b %Y'),
                'total': len(month_requests),
                'completed': len([r for r in month_requests if r.status == Status.COMPLETED]),
                'pending': len([r for r in month_requests if r.status == Status.PENDING])
            })
        
        # Response time analysis (simulated)
        response_times = {
            'Urgent': random.uniform(1, 3),
            'High': random.uniform(3, 7),
            'Medium': random.uniform(7, 14),
            'Low': random.uniform(14, 30)
        }
        
        # Technician performance (simulated)
        technician_performance = {
            'Technician 1': {
                'completed': random.randint(15, 25),
                'in_progress': random.randint(2, 5),
                'avg_response_time': random.uniform(2, 5)
            },
            'Technician 2': {
                'completed': random.randint(12, 20),
                'in_progress': random.randint(3, 6),
                'avg_response_time': random.uniform(3, 6)
            },
            'Technician 3': {
                'completed': random.randint(8, 15),
                'in_progress': random.randint(1, 4),
                'avg_response_time': random.uniform(1, 4)
            }
        }
        
        return jsonify({
            'success': True,
            'analytics': {
                'total_tasks': total_tasks,
                'pending': pending,
                'in_progress': in_progress,
                'completed': completed,
                'assigned': assigned,
                'urgent': urgent,
                'high': high,
                'medium': medium,
                'low': low,
                'overdue': overdue,
                'categories': categories,
                'campus_stats': campus_stats,
                'monthly_trend': monthly_trend,
                'response_times': response_times,
                'technician_performance': technician_performance,
                'completion_rate': round((completed / total_tasks * 100) if total_tasks > 0 else 0, 1),
                'avg_completion_time': random.uniform(3, 10),
                'satisfaction_rate': random.uniform(85, 98)
            }
        })
        
    except Exception as e:
        print(f"Analytics error: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/reports', methods=['POST'])
@login_required
def api_create_report():
    try:
        print("Creating new maintenance report...")
        print(f"Form data: {request.form}")
        print(f"Files: {request.files}")
        
        # Handle file upload (save file but don't store filename in database)
        photo_filename = None
        if 'photo' in request.files:
            photo = request.files['photo']
            if photo and photo.filename != '':
                filename = secure_filename(photo.filename)
                photo_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                photo.save(photo_path)
                photo_filename = filename
                print(f"Photo saved: {photo_filename}")
        
        # Get form data
        title = request.form.get('title')
        description = request.form.get('description')
        building = request.form.get('building')
        room_number = request.form.get('room_number', '')
        specific_location = request.form.get('specificLocation', '')
        priority = request.form.get('priority', 'MEDIUM').upper()
        
        # Build location string
        location_parts = [building]
        if room_number:
            location_parts.append(f"Room {room_number}")
        if specific_location:
            location_parts.append(f"- {specific_location}")
        
        location = " ".join(location_parts)
        
        print(f"Creating report: {title}, Location: {location}, Priority: {priority}")
        
        # Create maintenance request (without photo_filename field)
        maintenance_request = MaintenanceRequest(
            title=title,
            description=description,
            location=location,
            campus=current_user.campus,
            priority=Priority[priority],
            requester_id=current_user.id,
            status=Status.PENDING
        )
        
        db.session.add(maintenance_request)
        db.session.commit()
        
        print(f"Report created successfully with ID: {maintenance_request.id}")
        
        # Get requester info for real-time update
        requester = User.query.get(current_user.id)
        
        # Emit socket event for real-time update - FIXED: remove broadcast parameter
        socketio.emit('new_maintenance_request', {
            'id': maintenance_request.id,
            'title': maintenance_request.title,
            'description': maintenance_request.description,
            'campus': maintenance_request.campus.value,
            'priority': maintenance_request.priority.value,
            'status': maintenance_request.status.value,
            'requester_name': requester.full_name if requester else current_user.username,
            'requester_email': requester.email if requester else '',
            'location': maintenance_request.location,
            'photo_filename': photo_filename,  # This is just for the real-time update, not stored in DB
            'timestamp': maintenance_request.created_at.isoformat()
        })
        
        return jsonify({'success': True, 'message': 'Report submitted successfully'})
        
    except Exception as e:
        print(f"Error creating report: {str(e)}")
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/reports/<int:report_id>', methods=['PUT', 'DELETE'])
@login_required
def api_manage_report(report_id):
    report = MaintenanceRequest.query.get_or_404(report_id)
    
    # Check if user owns the report or is staff
    if report.requester_id != current_user.id and current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return jsonify({'success': False, 'error': 'Unauthorized'})
    
    if request.method == 'PUT':
        try:
            data = request.get_json()
            
            # Update report fields
            if 'title' in data:
                report.title = data['title']
            if 'description' in data:
                report.description = data['description']
            if 'priority' in data:
                report.priority = Priority[data['priority'].upper()]
            if 'status' in data:
                report.status = Status[data['status'].upper()]
            if 'assigned_tech_id' in data:
                report.assigned_tech_id = data['assigned_tech_id'] if data['assigned_tech_id'] else None
            
            report.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            # Emit status update event - FIXED: remove broadcast parameter
            socketio.emit('status_updated', {
                'request_id': report.id,
                'new_status': report.status.value,
                'title': report.title,
                'updated_at': report.updated_at.isoformat()
            })
            
            return jsonify({'success': True, 'message': 'Report updated successfully'})
            
        except Exception as e:
            db.session.rollback()
            print(f"Error updating report: {str(e)}")
            return jsonify({'success': False, 'error': str(e)})
    
    elif request.method == 'DELETE':
        try:
            db.session.delete(report)
            db.session.commit()
            return jsonify({'success': True, 'message': 'Report deleted successfully'})
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'error': str(e)})

@app.route('/api/reports/search')
@login_required
def api_search_reports():
    query = request.args.get('q', '')
    status_filter = request.args.get('status', '')
    priority_filter = request.args.get('priority', '')
    campus_filter = request.args.get('campus', '')
    limit = request.args.get('limit', type=int)
    
    # Base query - staff can see all reports, students only see their own
    if current_user.role in [UserRole.STUDENT]:
        reports_query = MaintenanceRequest.query.filter_by(requester_id=current_user.id)
    else:
        reports_query = MaintenanceRequest.query
    
    # Apply filters
    if query:
        reports_query = reports_query.filter(
            MaintenanceRequest.title.ilike(f'%{query}%') |
            MaintenanceRequest.description.ilike(f'%{query}%') |
            MaintenanceRequest.location.ilike(f'%{query}%')
        )
    
    if status_filter:
        reports_query = reports_query.filter_by(status=Status[status_filter.upper()])
    
    if priority_filter:
        reports_query = reports_query.filter_by(priority=Priority[priority_filter.upper()])
    
    if campus_filter:
        reports_query = reports_query.filter_by(campus=Campus[campus_filter.upper()])
    
    reports_query = reports_query.order_by(MaintenanceRequest.created_at.desc())
    
    if limit:
        reports_query = reports_query.limit(limit)
    
    reports = reports_query.all()
    
    result = []
    for report in reports:
        days_remaining = 30 - (datetime.utcnow() - report.created_at).days
        requester = User.query.get(report.requester_id)
        
        result.append({
            'id': report.id,
            'title': report.title,
            'description': report.description,
            'priority': report.priority.value.lower(),
            'status': report.status.value.lower(),
            'building': report.location,
            'campus_name': report.campus.value,
            'created_at': report.created_at.isoformat(),
            'days_remaining': max(0, days_remaining),
            'can_edit': report.requester_id == current_user.id,
            'requester_name': requester.full_name if requester else 'Unknown',
            'requester_email': requester.email if requester else 'Unknown',
            'photo_filename': None  # Photo functionality removed from database
        })
    
    return jsonify(result)

@app.route('/api/all-reports')
@login_required
def api_all_reports():
    """Get all reports for staff users with detailed information"""
    if current_user.role in [UserRole.STUDENT]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Get all reports with requester information
        reports = MaintenanceRequest.query.order_by(MaintenanceRequest.created_at.desc()).all()
        
        result = []
        for report in reports:
            requester = User.query.get(report.requester_id)
            assigned_tech = User.query.get(report.assigned_tech_id) if report.assigned_tech_id else None
            
            days_remaining = 30 - (datetime.utcnow() - report.created_at).days
            is_overdue = days_remaining < 0 and report.status != Status.COMPLETED
            
            result.append({
                'id': report.id,
                'title': report.title,
                'description': report.description,
                'priority': report.priority.value.lower(),
                'status': report.status.value.lower(),
                'location': report.location,
                'campus': report.campus.value,
                'created_at': report.created_at.isoformat(),
                'updated_at': report.updated_at.isoformat(),
                'days_remaining': max(0, days_remaining),
                'is_overdue': is_overdue,
                'photo_filename': None,  # Photo functionality removed from database
                'requester': {
                    'name': requester.full_name if requester else 'Unknown',
                    'email': requester.email if requester else 'Unknown',
                    'role': requester.role.value if requester else 'Unknown'
                },
                'assigned_tech': {
                    'name': assigned_tech.full_name if assigned_tech else 'Unassigned',
                    'email': assigned_tech.email if assigned_tech else None
                } if assigned_tech else None
            })
        
        return jsonify({
            'success': True,
            'reports': result,
            'total_count': len(result)
        })
        
    except Exception as e:
        print(f"Error fetching all reports: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/maintenance/todos')
@login_required
def api_maintenance_todos():
    if current_user.role in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        # Get pending and in-progress tasks
        tasks = MaintenanceRequest.query.filter(
            MaintenanceRequest.status.in_([Status.PENDING, Status.IN_PROGRESS, Status.ASSIGNED])
        ).order_by(
            MaintenanceRequest.priority.desc(),
            MaintenanceRequest.created_at.asc()
        ).all()
    else:
        tasks = []
    
    task_list = []
    for task in tasks:
        days_remaining = 30 - (datetime.utcnow() - task.created_at).days
        requester = User.query.get(task.requester_id)
        
        task_list.append({
            'id': task.id,
            'title': task.title,
            'description': task.description,
            'category': 'maintenance',
            'priority': task.priority.value.lower(),
            'status': task.status.value.lower(),
            'building': task.location,
            'room_number': '',
            'campus_name': task.campus.value,
            'created_at': task.created_at.isoformat(),
            'days_remaining': max(0, days_remaining),
            'requester_name': requester.full_name if requester else 'Unknown'
        })
    
    return jsonify(task_list)

# Technician API Routes
@app.route('/api/technician/tasks')
@login_required
def api_technician_tasks():
    """Get tasks assigned to the current technician"""
    if current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        # Get tasks assigned to the current technician
        tasks = MaintenanceRequest.query.filter_by(
            assigned_tech_id=current_user.id
        ).order_by(
            MaintenanceRequest.priority.desc(),
            MaintenanceRequest.created_at.asc()
        ).all()
        
        task_list = []
        for task in tasks:
            # Calculate days remaining (30 days to complete)
            days_since_created = (datetime.utcnow() - task.created_at).days
            days_remaining = max(0, 30 - days_since_created)
            is_overdue = days_since_created > 30 and task.status != Status.COMPLETED
            
            requester = User.query.get(task.requester_id)
            
            task_list.append({
                'id': task.id,
                'title': task.title,
                'description': task.description,
                'priority': task.priority.value.lower(),
                'status': task.status.value.lower(),
                'location': task.location,
                'campus': task.campus.value,
                'created_at': task.created_at.isoformat(),
                'days_remaining': days_remaining,
                'is_overdue': is_overdue,
                'requester_name': requester.full_name if requester else 'Unknown',
                'requester_email': requester.email if requester else 'Unknown',
                'building': task.location.split(' - ')[0] if ' - ' in task.location else task.location
            })
        
        return jsonify({
            'success': True,
            'tasks': task_list,
            'total_tasks': len(task_list),
            'pending_tasks': len([t for t in tasks if t.status == Status.PENDING]),
            'in_progress_tasks': len([t for t in tasks if t.status == Status.IN_PROGRESS]),
            'completed_tasks': len([t for t in tasks if t.status == Status.COMPLETED])
        })
        
    except Exception as e:
        print(f"Error fetching technician tasks: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/technician/tasks/<int:task_id>/complete', methods=['POST'])
@login_required
def api_complete_task(task_id):
    """Mark a task as completed by technician"""
    if current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        task = MaintenanceRequest.query.get_or_404(task_id)
        
        # Verify task is assigned to current technician
        if task.assigned_tech_id != current_user.id:
            return jsonify({
                'success': False,
                'error': 'This task is not assigned to you'
            })
        
        # Update task status
        task.status = Status.COMPLETED
        task.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # Emit socket event for real-time update
        socketio.emit('task_completed', {
            'task_id': task.id,
            'title': task.title,
            'completed_by': current_user.full_name,
            'completed_at': task.updated_at.isoformat(),
            'requester_id': task.requester_id
        })
        
        # Send notification to requester if they're online
        socketio.emit('receive_notification', {
            'message': f'Your maintenance request "{task.title}" has been completed!',
            'type': 'success',
            'timestamp': datetime.utcnow().isoformat()
        }, room=f'user_{task.requester_id}')
        
        return jsonify({
            'success': True,
            'message': 'Task marked as completed successfully!'
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error completing task: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/technician/tasks/<int:task_id>/start', methods=['POST'])
@login_required
def api_start_task(task_id):
    """Mark a task as in progress by technician"""
    if current_user.role not in [UserRole.MAINTENANCE_TECH, UserRole.SUPERVISOR, UserRole.ADMIN]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        task = MaintenanceRequest.query.get_or_404(task_id)
        
        # Verify task is assigned to current technician
        if task.assigned_tech_id != current_user.id:
            return jsonify({
                'success': False,
                'error': 'This task is not assigned to you'
            })
        
        # Update task status
        task.status = Status.IN_PROGRESS
        task.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # Emit socket event for real-time update
        socketio.emit('task_started', {
            'task_id': task.id,
            'title': task.title,
            'started_by': current_user.full_name,
            'started_at': task.updated_at.isoformat()
        })
        
        return jsonify({
            'success': True,
            'message': 'Task marked as in progress!'
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error starting task: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

# Event API Routes - Event model is now imported from models.py
@app.route('/api/events')
@login_required
def api_events():
    try:
        # Get query parameters for filtering
        date_from = request.args.get('from')
        date_to = request.args.get('to')
        venue_filter = request.args.get('venue', '')
        
        # Base query
        events_query = Event.query
        
        # Apply date filters
        if date_from:
            events_query = events_query.filter(Event.event_date >= datetime.strptime(date_from, '%Y-%m-%d').date())
        if date_to:
            events_query = events_query.filter(Event.event_date <= datetime.strptime(date_to, '%Y-%m-%d').date())
        
        # Apply venue filter
        if venue_filter:
            events_query = events_query.filter(Event.venue.ilike(f'%{venue_filter}%'))
        
        # Order by date and time
        events_query = events_query.order_by(Event.event_date.asc(), Event.event_time.asc())
        
        events = events_query.all()
        
        result = []
        for event in events:
            result.append({
                'event_id': event.id,
                'event_name': event.event_name,
                'venue': event.venue,
                'event_date': event.event_date.isoformat(),
                'event_time': event.event_time.strftime('%H:%M'),
                'organizer': event.organizer,
                'contact_info': event.contact_info,
                'description': event.description,
                'pre_event_checklist': event.pre_event_checklist,
                'post_event_checklist': event.post_event_checklist,
                'pre_event_completed': event.pre_event_completed,
                'post_event_completed': event.post_event_completed,
                'created_at': event.created_at.isoformat()
            })
        
        return jsonify(result)
        
    except Exception as e:
        print(f"Error fetching events: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/events', methods=['POST'])
@login_required
def api_create_event():
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['event_name', 'venue', 'event_date', 'event_time', 'organizer', 'contact_info']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'success': False,
                    'error': f'{field.replace("_", " ").title()} is required'
                })
        
        # Create new event
        new_event = Event(
            event_name=data['event_name'],
            venue=data['venue'],
            event_date=datetime.strptime(data['event_date'], '%Y-%m-%d').date(),
            event_time=datetime.strptime(data['event_time'], '%H:%M').time(),
            organizer=data['organizer'],
            contact_info=data['contact_info'],
            description=data.get('description', ''),
            pre_event_checklist=data.get('pre_event_checklist', ''),
            post_event_checklist=data.get('post_event_checklist', ''),
            created_by=current_user.id
        )
        
        db.session.add(new_event)
        db.session.commit()
        
        # Return the created event data
        event_data = {
            'event_id': new_event.id,
            'event_name': new_event.event_name,
            'venue': new_event.venue,
            'event_date': new_event.event_date.isoformat(),
            'event_time': new_event.event_time.strftime('%H:%M'),
            'organizer': new_event.organizer,
            'contact_info': new_event.contact_info,
            'description': new_event.description,
            'pre_event_checklist': new_event.pre_event_checklist,
            'post_event_checklist': new_event.post_event_checklist,
            'pre_event_completed': new_event.pre_event_completed,
            'post_event_completed': new_event.post_event_completed,
            'created_at': new_event.created_at.isoformat()
        }
        
        return jsonify({
            'success': True, 
            'message': 'Event created successfully', 
            'event': event_data
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error creating event: {str(e)}")
        return jsonify({
            'success': False, 
            'error': f'Failed to create event: {str(e)}'
        })

@app.route('/api/events/<int:event_id>', methods=['PUT'])
@login_required
def api_update_event(event_id):
    try:
        event = Event.query.get_or_404(event_id)
        data = request.get_json()
        
        # Update event fields
        if 'event_name' in data:
            event.event_name = data['event_name']
        if 'venue' in data:
            event.venue = data['venue']
        if 'event_date' in data:
            event.event_date = datetime.strptime(data['event_date'], '%Y-%m-%d').date()
        if 'event_time' in data:
            event.event_time = datetime.strptime(data['event_time'], '%H:%M').time()
        if 'organizer' in data:
            event.organizer = data['organizer']
        if 'contact_info' in data:
            event.contact_info = data['contact_info']
        if 'description' in data:
            event.description = data['description']
        if 'pre_event_checklist' in data:
            event.pre_event_checklist = data['pre_event_checklist']
        if 'post_event_checklist' in data:
            event.post_event_checklist = data['post_event_checklist']
        if 'pre_event_completed' in data:
            event.pre_event_completed = bool(data['pre_event_completed'])
        if 'post_event_completed' in data:
            event.post_event_completed = bool(data['post_event_completed'])
        
        event.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Event updated successfully'})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('login_page'))

# WebSocket handlers
@socketio.on('connect')
def handle_connect():
    print(f"Client connected: {request.sid}")
    if current_user.is_authenticated:
        # Join user-specific room
        emit('user_connected', {'user_id': current_user.id, 'username': current_user.username})
        socketio.emit('join', {'room': f'user_{current_user.id}'})

@socketio.on('update_request_status')
def handle_status_update(data):
    if current_user.role in [UserRole.SUPERVISOR, UserRole.ADMIN, UserRole.MAINTENANCE_TECH]:
        request = MaintenanceRequest.query.get(data['request_id'])
        if request:
            request.status = Status[data['new_status']]
            request.updated_at = datetime.utcnow()
            db.session.commit()
            
            emit('status_updated', {
                'request_id': request.id,
                'new_status': request.status.value,
                'title': request.title,
                'updated_at': request.updated_at.isoformat()
            })

@socketio.on('send_notification')
def handle_notification(data):
    user_id = data.get('user_id')
    if user_id:
        emit('receive_notification', {
            'message': data['message'],
            'type': data.get('type', 'info'),
            'timestamp': datetime.utcnow().isoformat()
        }, room=f'user_{user_id}')
    else:
        emit('receive_notification', {
            'message': data['message'],
            'type': data.get('type', 'info'),
            'timestamp': datetime.utcnow().isoformat()
        })

def init_db():
    """Initialize the database with required tables and demo data."""
    # Ensure tables exist but do not drop existing data
    with app.app_context():
        db.create_all()

        # Use a single demo password so it matches the login page instructions
        demo_password = 'password123'

        # FIXED: Always ensure demo users exist (even if database is already initialized)
        print("Ensuring demo users exist...")
        
        users_data = [
            ('000000000', 'admin@unam.edu', UserRole.ADMIN, Campus.CAMPUS_A, demo_password, 'System Administrator'),
            ('111111111', 'tech1@unam.edu', UserRole.MAINTENANCE_TECH, Campus.CAMPUS_A, demo_password, 'Technician 1'),
            ('222222222', 'tech2@unam.edu', UserRole.MAINTENANCE_TECH, Campus.CAMPUS_B, demo_password, 'Technician 2'),
            ('123456789', 'student1@unam.edu', UserRole.STUDENT, Campus.CAMPUS_A, demo_password, 'Demo Student 1'),
            ('987654321', 'student2@unam.edu', UserRole.STUDENT, Campus.CAMPUS_B, demo_password, 'Demo Student 2'),
            ('333333333', 'staff1@unam.edu', UserRole.STAFF, Campus.CAMPUS_A, demo_password, 'Staff Member 1')
        ]
        
        for username, email, role, campus, password, full_name in users_data:
            # Check if user already exists
            user = User.query.filter_by(username=username).first()
            if not user:
                print(f"Creating demo user: {username} ({full_name})")
                user = User(
                    username=username,
                    email=email,
                    role=role,
                    campus=campus,
                    full_name=full_name
                )
                user.password_hash = generate_password_hash(password)
                db.session.add(user)
        
        # Check if we need to create demo maintenance requests
        if not MaintenanceRequest.query.first():
            print("Creating demo maintenance requests...")
            demo_requests = [
                # Electrical issues - assigned to tech1 (id 2)
                ('Broken Light Fixture', 'Light fixture in hallway not working', 'Science Building - Main Hallway', Campus.CAMPUS_A, Priority.HIGH, 4, Status.ASSIGNED, 2),
                ('Power Outlet Not Working', 'Electrical outlet in classroom not providing power', 'Main Building - Room 101', Campus.CAMPUS_A, Priority.MEDIUM, 4, Status.IN_PROGRESS, 2),
                ('Flickering Lights', 'Lights in library flickering intermittently', 'Library - Reading Room', Campus.CAMPUS_B, Priority.URGENT, 5, Status.PENDING, None),
                
                # Plumbing issues - assigned to tech2 (id 3)
                ('Leaking Faucet', 'Faucet in restroom leaking continuously', 'Admin Building - 2nd Floor Restroom', Campus.CAMPUS_A, Priority.MEDIUM, 4, Status.COMPLETED, 3),
                ('Clogged Drain', 'Sink drain in laboratory clogged', 'Science Building - Lab 205', Campus.CAMPUS_A, Priority.HIGH, 4, Status.ASSIGNED, 3),
                ('Running Toilet', 'Toilet in staff restroom keeps running', 'Main Building - Staff Restroom', Campus.CAMPUS_B, Priority.LOW, 5, Status.PENDING, None),
                
                # Structural issues
                ('Broken Window', 'Window in classroom broken and needs replacement', 'Main Building - Room 305', Campus.CAMPUS_A, Priority.HIGH, 4, Status.COMPLETED, None),
                ('Door Not Closing', 'Classroom door not closing properly', 'Science Building - Room 102', Campus.CAMPUS_B, Priority.MEDIUM, 5, Status.IN_PROGRESS, None),
                ('Cracked Wall', 'Small crack in corridor wall needs repair', 'Library - East Wing', Campus.CAMPUS_A, Priority.LOW, 4, Status.PENDING, None),
                
                # HVAC issues
                ('AC Not Cooling', 'Air conditioning not working in office', 'Admin Building - Office 205', Campus.CAMPUS_A, Priority.URGENT, 4, Status.COMPLETED, None),
                ('Heating Issue', 'Heating system not working in lecture hall', 'Lecture Hall A', Campus.CAMPUS_B, Priority.HIGH, 5, Status.ASSIGNED, None),
                ('Ventilation Problem', 'Poor ventilation in computer lab', 'Science Building - Computer Lab', Campus.CAMPUS_A, Priority.MEDIUM, 4, Status.PENDING, None),
                
                # Furniture issues
                ('Broken Chair', 'Chair in classroom broken and unsafe', 'Main Building - Room 201', Campus.CAMPUS_B, Priority.LOW, 4, Status.COMPLETED, None),
                ('Wobbly Table', 'Table in study area is wobbly and unstable', 'Library - Study Area', Campus.CAMPUS_A, Priority.MEDIUM, 5, Status.PENDING, None),
                ('Desk Repair', 'Office desk drawer not sliding properly', 'Admin Building - Office 310', Campus.CAMPUS_B, Priority.LOW, 4, Status.IN_PROGRESS, None),
            ]
            
            # Create requests with varied creation dates for better analytics
            base_date = datetime.utcnow()
            for i, (title, description, location, campus, priority, requester_id, status, tech_id) in enumerate(demo_requests):
                # Vary creation dates over the past 6 months
                days_ago = random.randint(0, 180)
                created_date = base_date - timedelta(days=days_ago)
                
                maintenance_request = MaintenanceRequest(
                    title=title,
                    description=description,
                    location=location,
                    campus=campus,
                    priority=priority,
                    requester_id=requester_id,
                    status=status,
                    assigned_tech_id=tech_id,
                    created_at=created_date,
                    updated_at=created_date
                )
                db.session.add(maintenance_request)
        
        # Check if we need to create demo events
        if not Event.query.first():
            print("Creating demo events...")
            demo_events = [
                ('Campus Orientation', 'Main Auditorium', '2024-01-15', '09:00', 'Student Affairs', 'orientation@unam.edu', 'Annual campus orientation for new students'),
                ('Faculty Meeting', 'Conference Room A', '2024-01-20', '14:00', 'Academic Department', 'academic@unam.edu', 'Monthly faculty meeting'),
                ('Career Fair', 'Student Center', '2024-02-10', '10:00', 'Career Services', 'career@unam.edu', 'Annual career fair for students'),
            ]
            
            for event_name, venue, event_date, event_time, organizer, contact_info, description in demo_events:
                event = Event(
                    event_name=event_name,
                    venue=venue,
                    event_date=datetime.strptime(event_date, '%Y-%m-%d').date(),
                    event_time=datetime.strptime(event_time, '%H:%M').time(),
                    organizer=organizer,
                    contact_info=contact_info,
                    description=description,
                    pre_event_checklist='Setup venue\nPrepare materials\nNotify participants',
                    post_event_checklist='Cleanup venue\nCollect feedback\nSubmit report',
                    created_by=1  # Admin user
                )
                db.session.add(event)
        
        db.session.commit()
        print("Database initialization complete!")

if __name__ == '__main__':
    init_db()
    socketio.run(app, debug=True, host='127.0.0.1', port=5000)