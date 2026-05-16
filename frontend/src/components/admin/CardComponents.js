import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Edit, Trash2 } from 'lucide-react';

const MANAGER_LABELS = { manager: 'Store Manager', manager_mobile: 'SM Mobile', manager_accounts: 'SM Accounts' };
const HEAD_LABELS = { head: 'Retail Head', head_mobile: 'RH Mobile', head_marketing: 'Marketing Head', head_accounts: 'Accounts Head' };
const DAY_LABELS = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];

const FrequencyBadge = ({ task }) => {
  const freq = task.frequency || 'daily';
  if (freq === 'weekly') {
    const days = (task.weeklyDays || []).sort().map((d) => DAY_LABELS[d]).join(', ');
    return <span className="inline-block px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-blue-100 text-blue-700 border border-blue-200">Weekly · {days || '—'}</span>;
  }
  if (freq === 'one_time') {
    if (task.isOneTimeComplete) {
      return <span className="inline-block px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-green-100 text-green-700 border border-green-200">✓ Completed ({task.submittedStores}/{task.eligibleStores})</span>;
    }
    return <span className="inline-block px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-amber-100 text-amber-700 border border-amber-200">One-Time · {task.submittedStores ?? 0}/{task.eligibleStores ?? '?'}</span>;
  }
  return <span className="inline-block px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-gray-100 text-gray-600 border border-gray-200">Daily</span>;
};

export const TaskCard = ({ task, onEdit, onDelete }) => (
  <Card className="card-hover" data-testid={`task-card-${task.id}`}>
    <CardHeader>
      <div className="flex items-start justify-between">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-1"><CardTitle className="text-base">{task.title}</CardTitle></div>
          <FrequencyBadge task={task} />
          <CardDescription className="text-xs mt-2">{task.description}</CardDescription>
        </div>
        <div className="flex space-x-1">
          <Button variant="ghost" size="sm" onClick={() => onEdit(task)} data-testid={`edit-task-${task.id}`}>
            <Edit className="w-4 h-4" />
          </Button>
          <Button variant="ghost" size="sm" onClick={() => onDelete(task.id)} data-testid={`delete-task-${task.id}`}>
            <Trash2 className="w-4 h-4 text-red-500" />
          </Button>
        </div>
      </div>
    </CardHeader>
    <CardContent>
      <div className="space-y-1 text-xs text-muted-foreground">
        {task.requiresImages && <p>• Requires {task.maxImages} images</p>}
        {task.requiresText && (
          <p>• Text input: {task.textPrompt ? task.textPrompt.substring(0, 50) + (task.textPrompt.length > 50 ? '...' : '') : 'Yes'}</p>
        )}
        <p>• Assigned: {MANAGER_LABELS[task.assignedManagerType] || 'Store Manager'}</p>
        <p>• Reviewer: {HEAD_LABELS[task.reviewerHeadType] || 'Retail Head'}</p>
        {task.hasStartTime && task.startTime && <p>• Starts at: {task.startTime}</p>}
        {task.hasDeadline && <p>• Deadline: {task.deadlineTime}</p>}
      </div>
    </CardContent>
  </Card>
);

export const UserCard = ({ user, onEdit, onDelete }) => (
  <Card className="card-hover" data-testid={`user-card-${user.id}`}>
    <CardHeader>
      <div className="flex items-start justify-between">
        <div>
          <CardTitle className="text-base">{user.email}</CardTitle>
          <CardDescription className="text-xs mt-1">
            <span className="inline-flex items-center px-2 py-1 rounded-full text-xs font-medium bg-secondary">
              {user.role}
            </span>
          </CardDescription>
        </div>
        <div className="flex space-x-1">
          <Button variant="ghost" size="sm" onClick={() => onEdit(user)} data-testid={`edit-user-${user.id}`}>
            <Edit className="w-4 h-4" />
          </Button>
          <Button variant="ghost" size="sm" onClick={() => onDelete(user.id)} data-testid={`delete-user-${user.id}`}>
            <Trash2 className="w-4 h-4 text-red-500" />
          </Button>
        </div>
      </div>
    </CardHeader>
    {(user.storeName || user.mobile !== undefined || user.assignedStores?.length > 0 || user.assignedRetailHeads?.length > 0) && (
      <CardContent>
        {user.storeName && <p className="text-sm text-muted-foreground">Store: {user.storeName}</p>}
        {user.mobile ? (
          <p className="text-sm text-muted-foreground flex items-center gap-1">
            📱 <span className="font-mono">+91 {user.mobile}</span>
          </p>
        ) : (
          <p className="text-sm text-amber-600 flex items-center gap-1" data-testid={`user-no-mobile-${user.id}`}>
            ⚠ Mobile not set
          </p>
        )}
        {user.assignedStores?.length > 0 && <p className="text-sm text-muted-foreground">Assigned Stores: {user.assignedStores.length}</p>}
        {user.assignedRetailHeads?.length > 0 && <p className="text-sm text-muted-foreground">Retail Heads: {user.assignedRetailHeads.length}</p>}
      </CardContent>
    )}
  </Card>
);
