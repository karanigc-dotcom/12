import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { CheckCircle2, Clock, Image as ImageIcon, TimerOff, MessageSquare } from 'lucide-react';

const TaskCard = ({ task, currentMinute, onSelect }) => {
  const isCompleted = task.isCompleted || false;
  const nowUtc = new Date(currentMinute);
  const istMs = nowUtc.getTime() + (5 * 60 + 30) * 60 * 1000;
  const istDate = new Date(istMs);

  let beforeStartTime = false;
  if (task.hasStartTime && task.startTime) {
    const [sh, sm] = task.startTime.split(':').map(Number);
    const istH = istDate.getUTCHours();
    const istM = istDate.getUTCMinutes();
    beforeStartTime = (istH < sh) || (istH === sh && istM < sm);
  }

  const renderSubmitButton = () => {
    if (isCompleted) {
      return (
        <Button disabled className="w-full bg-green-600 hover:bg-green-600 text-white cursor-not-allowed" data-testid={`submit-task-button-${task.id}`}>
          <CheckCircle2 className="w-4 h-4 mr-2" />
          SUBMITTED
        </Button>
      );
    }
    if (beforeStartTime) {
      return (
        <Button disabled variant="outline" className="w-full cursor-not-allowed" data-testid={`submit-task-button-${task.id}`}>
          <TimerOff className="w-4 h-4 mr-2" />
          Available at {task.startTime}
        </Button>
      );
    }
    return (
      <Button onClick={() => onSelect(task)} className="w-full btn-primary" data-testid={`submit-task-button-${task.id}`}>
        Submit Task
      </Button>
    );
  };

  return (
    <Card className={`card-hover ${isCompleted ? 'border-green-200' : ''}`} data-testid={`task-card-${task.id}`}>
      <CardHeader>
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <CardTitle className="text-base flex items-center space-x-2">
              <span>{task.title}</span>
              {isCompleted && <CheckCircle2 className="w-5 h-5 text-green-600" />}
            </CardTitle>
            <CardDescription className="text-sm mt-1">{task.description}</CardDescription>
          </div>
        </div>
        <div className="flex items-center space-x-4 mt-3 text-xs text-muted-foreground flex-wrap">
          {task.requiresImages && (
            <div className="flex items-center space-x-1">
              <ImageIcon className="w-4 h-4" />
              <span>Max {task.maxImages} photos</span>
            </div>
          )}
          {task.requiresText && (
            <div className="flex items-center space-x-1">
              <MessageSquare className="w-4 h-4" />
              <span>Text input</span>
            </div>
          )}
          {task.hasStartTime && task.startTime && (
            <div className={`flex items-center space-x-1 ${beforeStartTime ? 'text-orange-600 font-medium' : ''}`}>
              <TimerOff className="w-4 h-4" />
              <span>Opens: {task.startTime}</span>
            </div>
          )}
          {task.hasDeadline && (
            <div className="flex items-center space-x-1">
              <Clock className="w-4 h-4" />
              <span>Due: {task.deadlineTime}</span>
            </div>
          )}
        </div>
      </CardHeader>
      <CardContent>{renderSubmitButton()}</CardContent>
    </Card>
  );
};

export default TaskCard;
