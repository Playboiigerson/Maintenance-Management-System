// CampusFix Maintenance System - Enhanced Version
class CampusFixApp {
    constructor() {
        this.currentUser = null;
        this.currentTheme = localStorage.getItem('theme') || 'light';
        this.notificationQueue = [];
        this.isShowingNotification = false;
        this.init();
    }

    init() {
        this.setTheme(this.currentTheme);
        this.setupEventListeners();
        this.loadUserData();
        this.setupBackgroundSlideshow();
    }

    setupEventListeners() {
        // Theme toggle
        document.getElementById('themeToggle')?.addEventListener('click', () => {
            this.toggleTheme();
        });

        // Search functionality
        document.getElementById('searchReports')?.addEventListener('input', (e) => {
            this.debounce(() => this.searchReports(e.target.value), 300);
        });

        // Filter changes
        document.querySelectorAll('.report-filter').forEach(filter => {
            filter.addEventListener('change', () => {
                this.applyFilters();
            });
        });
    }

    setupBackgroundSlideshow() {
        const slideshow = document.querySelector('.background-slideshow');
        if (!slideshow) return;

        // Slideshow is handled by CSS animations
    }

    setTheme(theme) {
        this.currentTheme = theme;
        document.documentElement.setAttribute('data-theme', theme);
        localStorage.setItem('theme', theme);

        // Update theme toggle icon
        const themeToggle = document.getElementById('themeToggle');
        if (themeToggle) {
            themeToggle.innerHTML = theme === 'dark' 
                ? '<i class="fas fa-sun"></i>'
                : '<i class="fas fa-moon"></i>';
        }
    }

    toggleTheme() {
        const newTheme = this.currentTheme === 'light' ? 'dark' : 'light';
        this.setTheme(newTheme);
    }

    loadUserData() {
        const userData = sessionStorage.getItem('user');
        if (userData) {
            this.currentUser = JSON.parse(userData);
            this.updateUIForUser();
        }
    }

    updateUIForUser() {
        // Update user-specific UI elements
        const userNameElements = document.querySelectorAll('#userName, #studentName, #staffName, #techName');
        userNameElements.forEach(el => {
            if (el && this.currentUser) el.textContent = this.currentUser.full_name;
        });

        const campusElements = document.querySelectorAll('#campusName, #currentCampus, #techCampus');
        campusElements.forEach(el => {
            if (el && this.currentUser) el.textContent = this.currentUser.campus_name;
        });
    }

    showNotification(message, type = 'info', duration = 5000) {
        const notification = {
            id: Date.now(),
            message,
            type,
            duration
        };

        this.notificationQueue.push(notification);
        this.processNotificationQueue();
    }

    processNotificationQueue() {
        if (this.isShowingNotification || this.notificationQueue.length === 0) return;

        this.isShowingNotification = true;
        const notification = this.notificationQueue.shift();
        this.displayNotification(notification);
    }

    displayNotification(notification) {
        const container = document.getElementById('notificationContainer');
        if (!container) return;

        const notificationEl = document.createElement('div');
        notificationEl.className = `notification ${notification.type}`;
        notificationEl.innerHTML = `
            <div class="notification-icon">
                <i class="fas fa-${this.getNotificationIcon(notification.type)}"></i>
            </div>
            <div class="notification-content">
                <p class="mb-0">${notification.message}</p>
            </div>
            <button class="notification-close" onclick="app.closeNotification(this.parentElement)">
                <i class="fas fa-times"></i>
            </button>
        `;

        container.appendChild(notificationEl);

        // Trigger animation
        setTimeout(() => notificationEl.classList.add('show'), 100);

        // Auto-remove after duration
        if (notification.duration > 0) {
            setTimeout(() => {
                this.closeNotification(notificationEl);
            }, notification.duration);
        }
    }

    closeNotification(notificationEl) {
        notificationEl.classList.remove('show');
        notificationEl.classList.add('hide');
        
        setTimeout(() => {
            if (notificationEl.parentNode) {
                notificationEl.parentNode.removeChild(notificationEl);
            }
            this.isShowingNotification = false;
            this.processNotificationQueue();
        }, 500);
    }

    getNotificationIcon(type) {
        const icons = {
            success: 'check-circle',
            error: 'exclamation-triangle',
            warning: 'exclamation-circle',
            info: 'info-circle'
        };
        return icons[type] || 'bell';
    }

    debounce(func, wait) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                clearTimeout(timeout);
                func(...args);
            };
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
        };
    }

    async searchReports(query) {
        try {
            const response = await fetch(`/api/reports/search?q=${encodeURIComponent(query)}`);
            const reports = await response.json();
            this.displayReports(reports);
        } catch (error) {
            console.error('Search error:', error);
            this.showNotification('Error searching reports', 'error');
        }
    }

    async applyFilters() {
        const statusFilter = document.getElementById('statusFilter')?.value || '';
        const priorityFilter = document.getElementById('priorityFilter')?.value || '';
        const searchQuery = document.getElementById('searchReports')?.value || '';

        let url = `/api/reports/search?q=${encodeURIComponent(searchQuery)}`;
        if (statusFilter) url += `&status=${statusFilter}`;
        if (priorityFilter) url += `&priority=${priorityFilter}`;

        try {
            const response = await fetch(url);
            const reports = await response.json();
            this.displayReports(reports);
        } catch (error) {
            console.error('Filter error:', error);
            this.showNotification('Error applying filters', 'error');
        }
    }

    displayReports(reports) {
        const container = document.getElementById('reportsContainer');
        if (!container) return;

        if (reports.length === 0) {
            container.innerHTML = `
                <div class="text-center py-5">
                    <i class="fas fa-inbox fa-3x text-muted mb-3"></i>
                    <h5>No reports found</h5>
                    <p class="text-muted">Try adjusting your search or filters</p>
                </div>
            `;
            return;
        }

        let html = '';
        reports.forEach(report => {
            const statusClass = this.getStatusClass(report.status);
            const priorityClass = this.getPriorityClass(report.priority);
            const daysClass = report.days_remaining < 7 ? 'text-danger' : 
                            report.days_remaining < 15 ? 'text-warning' : 'text-success';

            html += `
                <div class="task-item fade-in">
                    <div class="row align-items-center">
                        <div class="col-md-8">
                            <h6 class="mb-1">${report.title}</h6>
                            <p class="text-muted small mb-2">${report.description}</p>
                            <div class="d-flex gap-2 flex-wrap">
                                <span class="badge badge-modern ${priorityClass}">${report.priority}</span>
                                <span class="badge badge-modern ${statusClass}">${report.status}</span>
                                <small class="text-muted">
                                    <i class="fas fa-map-marker-alt me-1"></i>${report.building}
                                </small>
                            </div>
                        </div>
                        <div class="col-md-4 text-end">
                            <div class="mb-2">
                                <small class="${daysClass}">
                                    <i class="fas fa-clock me-1"></i>${report.days_remaining} days left
                                </small>
                            </div>
                            <div class="btn-group">
                                ${report.can_edit ? `
                                    <button class="btn btn-sm btn-outline-primary" onclick="app.editReport(${report.id})">
                                        <i class="fas fa-edit"></i>
                                    </button>
                                    <button class="btn btn-sm btn-outline-danger" onclick="app.deleteReport(${report.id})">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                ` : ''}
                                <button class="btn btn-sm btn-outline-info" onclick="app.viewReport(${report.id})">
                                    <i class="fas fa-eye"></i>
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        });

        container.innerHTML = html;
    }

    getStatusClass(status) {
        const classes = {
            'pending': 'bg-secondary',
            'in_progress': 'bg-warning',
            'in-progress': 'bg-warning',
            'completed': 'bg-success',
            'assigned': 'bg-info',
            'cancelled': 'bg-danger'
        };
        return classes[status] || 'bg-secondary';
    }

    getPriorityClass(priority) {
        const classes = {
            'low': 'bg-success',
            'medium': 'bg-info',
            'high': 'bg-warning',
            'urgent': 'bg-danger'
        };
        return classes[priority] || 'bg-secondary';
    }

    async editReport(reportId) {
        try {
            const response = await fetch(`/api/reports/${reportId}`);
            const report = await response.json();
            
            // Show edit modal with report data
            this.showEditModal(report);
        } catch (error) {
            console.error('Error fetching report:', error);
            this.showNotification('Error loading report', 'error');
        }
    }

    showEditModal(report) {
        // Implementation for edit modal
        this.showNotification('Edit feature coming soon!', 'info');
    }

    async deleteReport(reportId) {
        if (!confirm('Are you sure you want to delete this report?')) return;

        try {
            const response = await fetch(`/api/reports/${reportId}`, {
                method: 'DELETE'
            });

            const result = await response.json();

            if (result.success) {
                this.showNotification('Report deleted successfully', 'success');
                this.applyFilters(); // Refresh the list
            } else {
                this.showNotification('Error deleting report: ' + result.error, 'error');
            }
        } catch (error) {
            console.error('Error deleting report:', error);
            this.showNotification('Error deleting report', 'error');
        }
    }

    viewReport(reportId) {
        // Implementation for view report details
        this.showNotification('View details feature coming soon!', 'info');
    }

    // Technician notification methods
    showTechnicianNotification(message, type = 'info') {
        this.showNotification(`👨‍🔧 ${message}`, type);
    }

    // Add method to update task status
    async updateTaskStatus(taskId, status) {
        try {
            const response = await fetch(`/api/technician/tasks/${taskId}/${status}`, {
                method: 'POST'
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showNotification(`Task ${status} successfully!`, 'success');
                return true;
            } else {
                this.showNotification(`Failed to ${status} task: ${result.error}`, 'error');
                return false;
            }
        } catch (error) {
            console.error(`Error ${status} task:`, error);
            this.showNotification(`Error ${status} task`, 'error');
            return false;
        }
    }

    // Utility methods
    formatDate(dateString) {
        return new Date(dateString).toLocaleDateString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric'
        });
    }

    formatDateTime(dateString) {
        return new Date(dateString).toLocaleString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    }
}

// Image preview functionality
function setupImagePreview(inputId, previewId) {
    const input = document.getElementById(inputId);
    const preview = document.getElementById(previewId);
    
    if (input && preview) {
        input.addEventListener('change', function(e) {
            preview.innerHTML = '';
            
            if (this.files && this.files[0]) {
                const img = document.createElement('img');
                img.src = URL.createObjectURL(this.files[0]);
                img.style.maxWidth = '200px';
                img.style.maxHeight = '200px';
                img.className = 'img-thumbnail mt-2 rounded-lg';
                preview.appendChild(img);
            }
        });
    }
}

// Global functions for HTML onclick handlers
function logout() {
    if (confirm('Are you sure you want to logout?')) {
        sessionStorage.removeItem('user');
        window.location.href = '/logout';
    }
}

function showReportModal() {
    const modal = new bootstrap.Modal(document.getElementById('reportModal'));
    modal.show();
}

async function submitReport() {
    const formData = new FormData();
    
    formData.append('title', document.getElementById('reportTitle').value);
    formData.append('description', document.getElementById('description').value);
    formData.append('category', document.getElementById('category').value);
    formData.append('priority', document.getElementById('priority').value);
    formData.append('building', document.getElementById('building').value);
    formData.append('room_number', document.getElementById('roomNumber').value);
    formData.append('location', document.getElementById('specificLocation').value);
    
    const photo = document.getElementById('photo').files[0];
    if (photo) formData.append('photo', photo);

    try {
        const response = await fetch('/api/reports', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();

        if (result.success) {
            if (window.app) {
                window.app.showNotification('Report submitted successfully!', 'success');
            }
            bootstrap.Modal.getInstance(document.getElementById('reportModal')).hide();
            document.getElementById('reportForm').reset();
            document.getElementById('imagePreview').innerHTML = '';
            
            // Refresh reports if on a reports page
            if (typeof window.app.applyFilters === 'function') {
                window.app.applyFilters();
            }
        } else {
            if (window.app) {
                window.app.showNotification('Failed to submit report: ' + result.error, 'error');
            }
        }
    } catch (error) {
        console.error('Error submitting report:', error);
        if (window.app) {
            window.app.showNotification('Error submitting report. Please try again.', 'error');
        }
    }
}

// Global functions for technician actions
function markTaskComplete(taskId) {
    if (window.app) {
        window.app.updateTaskStatus(taskId, 'complete');
    }
}

function startWorkingOnTask(taskId) {
    if (window.app) {
        window.app.updateTaskStatus(taskId, 'start');
    }
}

// Initialize app when DOM is loaded
let app;
document.addEventListener('DOMContentLoaded', function() {
    app = new CampusFixApp();
    
    // Set up image previews
    setupImagePreview('photo', 'imagePreview');
    
    // Set current date for date inputs
    const today = new Date().toISOString().split('T')[0];
    document.querySelectorAll('input[type="date"]').forEach(input => {
        if (!input.value) input.value = today;
    });
});