import os

DEBUG = True
HOST = '0.0.0.0'
PORT = 5000
SECRET_KEY = os.environ.get('SECRET_KEY', 'court-management-secret-key-2024')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.environ.get('DATABASE_URL', f'sqlite:///{os.path.join(BASE_DIR, "court.db")}')

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'txt', 'jpg', 'jpeg', 'png', 'gif', 'bmp'}
MAX_CONTENT_LENGTH = 50 * 1024 * 1024

SMTP_SERVER = os.environ.get('SMTP_SERVER', '')
SMTP_PORT = int(os.environ.get('SMTP_PORT', 587))
SMTP_USER = os.environ.get('SMTP_USER', '')
SMTP_PASSWORD = os.environ.get('SMTP_PASSWORD', '')
FROM_EMAIL = os.environ.get('FROM_EMAIL', 'no-reply@court.gov.cn')

SCHEDULER_ENABLED = True

HEARING_REMINDER_DAYS_BEFORE = 3
DEADLINE_WARNING_DAYS_BEFORE = 7

PLAGIARISM_THRESHOLD = 70.0
HIGH_RISK_THRESHOLD = 85.0
AUTO_BLOCK_THRESHOLD = 90.0

QR_CHECKIN_BEFORE_MINUTES = 30
QR_CHECKIN_AFTER_MINUTES = 15

REFUND_APPROVAL_ROLES = ["审管办", "财务", "管理员"]
REFUND_EXECUTE_ROLES = ["财务", "管理员"]
