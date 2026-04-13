import { useState, useEffect } from 'react';
import axios from 'axios';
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

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const TasksManagement = () => {
  const [tasks, setTasks] = useState([]);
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
  });

  useEffect(() => {
    fetchTasks();
  }, []);

  const fetchTasks = async () => {
    try {
      const response = await axios.get(`${API}/admin/tasks`);
      setTasks(response.data);
    } catch (error) {
      devLog('Failed to load tasks:', error.message);
    }
  };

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
      fetchTasks();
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
    });
    setEditMode(true);
    setOpen(true);
  };

  const handleDelete = async (taskId) => {
    if (!window.confirm('Are you sure you want to delete this task?')) return;
    try {
      await axios.delete(`${API}/admin/tasks/${taskId}`);
      toast.success('Task deleted successfully');
      fetchTasks();
    } catch (error) {
      toast.error('Failed to delete task');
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
    });
    setEditMode(false);
    setCurrentTask(null);
  };

  return (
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
          <Card key={task.id} className="card-hover" data-testid={`task-card-${task.id}`}>
            <CardHeader>
              <div className="flex items-start justify-between">
                <div className="flex-1">
                  <CardTitle className="text-base">{task.title}</CardTitle>
                  <CardDescription className="text-xs mt-2">{task.description}</CardDescription>
                </div>
                <div className="flex space-x-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleEdit(task)}
                    data-testid={`edit-task-${task.id}`}
                  >
                    <Edit className="w-4 h-4" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDelete(task.id)}
                    data-testid={`delete-task-${task.id}`}
                  >
                    <Trash2 className="w-4 h-4 text-red-500" />
                  </Button>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="space-y-1 text-xs text-muted-foreground">
                {task.requiresImages && (
                  <p>• Requires {task.maxImages} images</p>
                )}
                {task.requiresText && (
                  <p>• Text input: {task.textPrompt ? task.textPrompt.substring(0, 50) + (task.textPrompt.length > 50 ? '...' : '') : 'Yes'}</p>
                )}
                <p>• Assigned: {{ manager: 'Store Manager', manager_mobile: 'SM Mobile', manager_accounts: 'SM Accounts' }[task.assignedManagerType] || 'Store Manager'}</p>
                <p>• Reviewer: {{ head: 'Retail Head', head_mobile: 'RH Mobile', head_marketing: 'Marketing Head', head_accounts: 'Accounts Head' }[task.reviewerHeadType] || 'Retail Head'}</p>
                {task.hasStartTime && task.startTime && (
                  <p>• Starts at: {task.startTime}</p>
                )}
                {task.hasDeadline && (
                  <p>• Deadline: {task.deadlineTime}</p>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
};

export default TasksManagement;
