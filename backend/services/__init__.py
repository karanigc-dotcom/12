# Services module - explicit re-exports for public API
from .geo import calculate_distance_meters as calculate_distance_meters
from .notifications import send_push_notification as send_push_notification
from .notifications import check_deadline_notifications as check_deadline_notifications
from .ai_verification import verify_serial_number_in_image as verify_serial_number_in_image
from .background import cleanup_old_photos as cleanup_old_photos
from .background import start_background_tasks as start_background_tasks
