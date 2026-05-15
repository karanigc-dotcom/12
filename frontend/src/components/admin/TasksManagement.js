import { useState } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Edit, ClipboardList } from 'lucide-react';
import { devLog } from '@/utils/logger';
import { TaskCard } from '@/components/admin/CardComponents';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const TasksManagement = () => {
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentTask, setCurrentTask] = useState(null);
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    requiresImages: true,
    maxImages: 3,
    requiresText: false,
    textPrompt: '',
    reviewerHeadType: 'head',
    assignedManagerType: 'manager',
    hasDeadline: false,
    deadlineTime: '',
    hasStartTime: false,
    startTime: '',
    frequency: 'daily',
    weeklyDays: [],
  });

  const { data: tasks = [], refetch: refetchTasks } = useFetch(['admin', 'tasks'], '/admin/tasks', { staleTime: 60_000 });
  const { confirm, ConfirmDialog } = useConfirm();

  const handleCreate = async () => {
    try {
      if (editMode) {
        await axios.put(`${API}/admin/tasks/${currentTask.id}`, formData);
        toast.success('Task updated successfully');
      } else {
        await axios.post(`${API}/admin/tasks`, formData);
        toast.success('Task created successfully');
      }
      setOpen(false);
      resetForm();
      refetchTasks();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to save task');
    }
  };

  const handleEdit = (task) => {
    setCurrentTask(task);
    setFormData({
      title: task.title,
      description: task.description,
      requiresImages: task.requiresImages,
      maxImages: task.maxImages,
      requiresText: task.requiresText || false,
      textPrompt: task.textPrompt || '',
      reviewerHeadType: task.reviewerHeadType || 'head',
      assignedManagerType: task.assignedManagerType || 'manager',
      hasDeadline: task.hasDeadline,
      deadlineTime: task.deadlineTime || '',
      hasStartTime: task.hasStartTime || false,
      startTime: task.startTime || '',
      frequency: task.frequency || 'daily',
      weeklyDays: task.weeklyDays || [],
    });
    setEditMode(true);
    setOpen(true);
  };

  const handleDelete = async (taskId) => {
    const ok = await confirm('Delete this task?', 'This will permanently remove the task template. Existing submissions will not be affected.');
    if (!ok) return;
    try {
      await axios.delete(`${API}/admin/tasks/${taskId}`);
      toast.success('Task deleted successfully');
      refetchTasks();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to delete task');
    }
  };

  const resetForm = () => {
    setFormData({
      title: '',
      description: '',
      requiresImages: true,
      maxImages: 3,
      requiresText: false,
      textPrompt: '',
      reviewerHeadType: 'head',
    assignedManagerType: 'manager',
      hasDeadline: false,
      deadlineTime: '',
      hasStartTime: false,
      startTime: '',
      frequency: 'daily',
      weeklyDays: [],
    });
    setEditMode(false);
    setCurrentTask(null);
  };

  return (
  <>
    <div>
      <div className="flex justify-between items-center mb-6">
        <h2 className="text-2xl font-semibold">Task Templates</h2>
        <Dialog open={open} onOpenChange={(isOpen) => {
          setOpen(isOpen);
          if (!isOpen) resetForm();
        }}>
          <DialogTrigger asChild>
            <Button className="btn-primary" data-testid="create-task-button">
              <ClipboardList className="w-4 h-4 mr-2" />
              Create Task
            </Button>
          </DialogTrigger>
          <DialogContent data-testid="create-task-dialog">
            <DialogHeader>
              <DialogTitle>{editMode ? 'Edit Task' : 'Create New Task'}</DialogTitle>
              <DialogDescription>Define a task template for store managers</DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <Label>Title</Label>
                <Input
                  value={formData.title}
                  onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                  placeholder="e.g., Display Window Setup"
                  data-testid="task-title-input"
                />
              </div>
              <div>
                <Label>Description</Label>
                <Textarea
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  placeholder="Detailed task instructions..."
                  rows={3}
                  data-testid="task-description-input"
                />
              </div>
              <div className="flex items-center justify-between">
                <Label>Requires Images</Label>
                <Switch
                  checked={formData.requiresImages}
                  onCheckedChange={(checked) => setFormData({ ...formData, requiresImages: checked })}
                  data-testid="task-requires-images-switch"
                />
              </div>
              {formData.requiresImages && (
                <div>
                  <Label>Max Images</Label>
                  <Input
                    type="number"
                    min="1"
                    max="3"
                    value={formData.maxImages}
                    onChange={(e) => setFormData({ ...formData, maxImages: parseInt(e.target.value) })}
                    data-testid="task-max-images-input"
                  />
                </div>
              )}
              <div className="flex items-center justify-between">
                <div>
                  <Label>Requires Text Input</Label>
                  <p className="text-xs text-muted-foreground">Manager answers a question by typing</p>
                </div>
                <Switch
                  checked={formData.requiresText}
                  onCheckedChange={(checked) => setFormData({ ...formData, requiresText: checked, textPrompt: checked ? formData.textPrompt : '' })}
                  data-testid="task-requires-text-switch"
                />
              </div>
              {formData.requiresText && (
                <div>
                  <Label>Question / Prompt</Label>
                  <Textarea
                    value={formData.textPrompt}
                    onChange={(e) => setFormData({ ...formData, textPrompt: e.target.value })}
                    placeholder="e.g., What is today's footfall count?"
                    rows={2}
                    data-testid="task-text-prompt-input"
                  />
                </div>
              )}
              <div>
                <Label>Assigned To (Manager)</Label>
                <Select value={formData.assignedManagerType} onValueChange={(v) => setFormData({ ...formData, assignedManagerType: v })}>
                  <SelectTrigger className="mt-1" data-testid="task-manager-type-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="manager">Store Manager</SelectItem>
                    <SelectItem value="manager_mobile">SM Mobile</SelectItem>
                    <SelectItem value="manager_accounts">SM Accounts</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Reviewed By (Head)</Label>
                <Select value={formData.reviewerHeadType} onValueChange={(v) => setFormData({ ...formData, reviewerHeadType: v })}>
                  <SelectTrigger className="mt-1" data-testid="task-reviewer-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="head">Retail Head</SelectItem>
                    <SelectItem value="head_mobile">Retail Head Mobile</SelectItem>
                    <SelectItem value="head_marketing">Marketing Head</SelectItem>
                    <SelectItem value="head_accounts">Accounts Head</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Frequency</Label>
                <Select value={formData.frequency} onValueChange={(v) => setFormData({ ...formData, frequency: v, weeklyDays: v === 'weekly' ? formData.weeklyDays : [] })}>
                  <SelectTrigger className="mt-1" data-testid="task-frequency-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="daily">Daily (every day)</SelectItem>
                    <SelectItem value="weekly">Weekly (specific days)</SelectItem>
                    <SelectItem value="one_time">One-Time (until all stores done)</SelectItem>
                  </SelectContent>
                </Select>
                {formData.frequency === 'weekly' && (
                  <div className="mt-2">
                    <Label className="text-xs text-muted-foreground">Active on days</Label>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d, idx) => {
                        const sel = formData.weeklyDays.includes(idx);
                        return (
                          <button key={idx} type="button"
                            onClick={() => setFormData({
                              ...formData,
                              weeklyDays: sel
                                ? formData.weeklyDays.filter(x => x !== idx)
                                : [...formData.weeklyDays, idx].sort(),
                            })}
                            className={`px-3 py-1 text-xs rounded-full border ${sel ? 'bg-primary text-primary-foreground border-primary' : 'bg-white border-gray-300 hover:bg-muted'}`}
                            data-testid={`task-day-${d.toLowerCase()}`}>
                            {d}
                          </button>
                        );
                      })}
                    </div>
                    {formData.weeklyDays.length === 0 && (
                      <p className="text-xs text-red-500 mt-1">Pick at least one day</p>
                    )}
                  </div>
                )}
                {formData.frequency === 'one_time' && (
                  <p className="text-xs text-muted-foreground mt-1">
                    Visible to managers until every eligible store submits at least once, then auto-hidden.
                  </p>
                )}
              </div>
              <div className="flex items-center justify-between">
                <Label>Has Deadline</Label>
                <Switch
                  checked={formData.hasDeadline}
                  onCheckedChange={(checked) => setFormData({ ...formData, hasDeadline: checked })}
                  data-testid="task-has-deadline-switch"
                />
              </div>
              {formData.hasDeadline && (
                <div>
                  <Label>Deadline Time (e.g., 10:00 AM)</Label>
                  <Input
                    type="time"
                    value={formData.deadlineTime}
                    onChange={(e) => setFormData({ ...formData, deadlineTime: e.target.value })}
                    data-testid="task-deadline-time-input"
                  />
                </div>
              )}
              <div className="flex items-center justify-between">
                <div>
                  <Label>Has Start Time</Label>
                  <p className="text-xs text-muted-foreground">Task cannot be submitted before this time</p>
                </div>
                <Switch
                  checked={formData.hasStartTime}
                  onCheckedChange={(checked) => setFormData({ ...formData, hasStartTime: checked, startTime: checked ? formData.startTime : '' })}
                  data-testid="task-has-start-time-switch"
                />
              </div>
              {formData.hasStartTime && (
                <div>
                  <Label>Start Time</Label>
                  <Input
                    type="time"
                    value={formData.startTime}
                    onChange={(e) => setFormData({ ...formData, startTime: e.target.value })}
                    data-testid="task-start-time-input"
                  />
                </div>
              )}
              <Button onClick={handleCreate} className="w-full btn-primary" data-testid="submit-task-button">
                {editMode ? 'Update Task' : 'Create Task'}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {tasks.map((task) => (
          <TaskCard key={task.id} task={task} onEdit={handleEdit} onDelete={handleDelete} />
        ))}
      </div>
    </div>
    <ConfirmDialog />
  </>
  );
};

export default TasksManagement;
