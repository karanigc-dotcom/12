import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import { format } from 'date-fns';

export const ManagerProgressCard = ({ todayStatus, completionPercentage }) => {
  if (!todayStatus) return null;
  return (
    <Card className="card-hover" data-testid="today-progress-card">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-lg">Today's Progress</CardTitle>
            <CardDescription className="text-sm mt-1">
              {format(new Date(), 'EEEE, MMMM d, yyyy')}
            </CardDescription>
          </div>
          <div className="text-right">
            <div className="text-3xl font-bold text-primary">{completionPercentage}%</div>
            <div className="text-xs text-muted-foreground">
              {todayStatus.completedTasks}/{todayStatus.totalTasks} completed
            </div>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <Progress value={completionPercentage} className="h-3" />
      </CardContent>
    </Card>
  );
};

export const SubmissionHistoryList = ({ submissions }) => (
  <div className="space-y-4">
    {submissions.map((submission) => (
      <Card key={submission.id} className="card-hover" data-testid={`submission-${submission.id}`}>
        <CardHeader>
          <div className="flex items-start justify-between">
            <div>
              <CardTitle className="text-base">{submission.taskTitle}</CardTitle>
              <CardDescription className="text-xs mt-1">
                {format(new Date(submission.submittedAt), 'MMM d, yyyy - h:mm a')}
              </CardDescription>
            </div>
            <span className={`status-badge status-${submission.status}`}>
              {submission.status}
            </span>
          </div>
        </CardHeader>
        {(submission.rating || submission.comments) && (
          <CardContent>
            {submission.rating && (
              <div className="mb-2">
                <Label className="text-xs text-muted-foreground">Rating</Label>
                <div className="flex items-center space-x-1 mt-1">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <span
                      key={star}
                      className={`text-lg ${
                        star <= submission.rating ? 'text-yellow-500' : 'text-gray-300'
                      }`}
                    >
                      ★
                    </span>
                  ))}
                </div>
              </div>
            )}
            {submission.comments && (
              <div>
                <Label className="text-xs text-muted-foreground">Feedback</Label>
                <p className="text-sm mt-1">{submission.comments}</p>
              </div>
            )}
          </CardContent>
        )}
      </Card>
    ))}
  </div>
);
