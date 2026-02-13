import { useEffect, useState } from 'react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Clock } from 'lucide-react';

const DeadlineReminder = ({ tasks, todayStatus }) => {
  const [upcomingDeadlines, setUpcomingDeadlines] = useState([]);

  useEffect(() => {
    const checkDeadlines = () => {
      const now = new Date();
      const currentHour = now.getHours();
      const currentMinute = now.getMinutes();
      const currentTime = currentHour * 60 + currentMinute;

      const upcoming = tasks
        .filter(task => {
          if (!task.hasDeadline || todayStatus?.submittedTaskIds?.includes(task.id)) {
            return false;
          }

          const [deadlineHour, deadlineMinute] = task.deadlineTime.split(':').map(Number);
          const deadlineInMinutes = deadlineHour * 60 + deadlineMinute;
          const minutesUntilDeadline = deadlineInMinutes - currentTime;

          return minutesUntilDeadline > 0 && minutesUntilDeadline <= 30;
        })
        .map(task => {
          const [deadlineHour, deadlineMinute] = task.deadlineTime.split(':').map(Number);
          const deadlineInMinutes = deadlineHour * 60 + deadlineMinute;
          const minutesUntilDeadline = deadlineInMinutes - currentTime;

          return {
            ...task,
            minutesLeft: minutesUntilDeadline
          };
        })
        .sort((a, b) => a.minutesLeft - b.minutesLeft);

      setUpcomingDeadlines(upcoming);
    };

    checkDeadlines();
    const interval = setInterval(checkDeadlines, 60000);
    return () => clearInterval(interval);
  }, [tasks, todayStatus]);

  if (upcomingDeadlines.length === 0) {
    return null;
  }

  return (
    <div className="space-y-3 mb-6" data-testid="deadline-reminders">
      {upcomingDeadlines.map(task => (
        <Alert 
          key={task.id} 
          className="border-yellow-500 bg-yellow-50" 
          data-testid={`deadline-alert-${task.id}`}
        >
          <Clock className="h-4 w-4 text-yellow-600" />
          <AlertTitle className="text-yellow-900 font-semibold">
            Deadline Reminder: {task.title}
          </AlertTitle>
          <AlertDescription className="text-yellow-800">
            <div className="flex items-center justify-between mt-1">
              <span>
                This task is due at <strong>{task.deadlineTime}</strong>
              </span>
              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-yellow-200 text-yellow-900">
                {task.minutesLeft} mins left
              </span>
            </div>
          </AlertDescription>
        </Alert>
      ))}
    </div>
  );
};

export default DeadlineReminder;
