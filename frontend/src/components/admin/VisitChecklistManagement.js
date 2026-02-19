import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Edit, ClipboardCheck, GripVertical } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const VisitChecklistManagement = () => {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentItem, setCurrentItem] = useState(null);
  const [formData, setFormData] = useState({ title: '', description: '', order: 0 });

  useEffect(() => { fetchItems(); }, []);

  const fetchItems = async () => {
    try {
      const res = await axios.get(`${API}/admin/visit-checklist`);
      setItems(res.data);
    } catch (e) { console.error(e); }
  };

  const handleSave = async () => {
    if (!formData.title.trim()) { toast.error('Title is required'); return; }
    try {
      if (editMode) {
        await axios.put(`${API}/admin/visit-checklist/${currentItem.id}`, formData);
        toast.success('Item updated');
      } else {
        await axios.post(`${API}/admin/visit-checklist`, { ...formData, order: items.length });
        toast.success('Item created');
      }
      setOpen(false);
      resetForm();
      fetchItems();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed to save'); }
  };

  const handleEdit = (item) => {
    setCurrentItem(item);
    setFormData({ title: item.title, description: item.description || '', order: item.order || 0 });
    setEditMode(true);
    setOpen(true);
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this checklist item?')) return;
    try {
      await axios.delete(`${API}/admin/visit-checklist/${id}`);
      toast.success('Deleted');
      fetchItems();
    } catch (e) { toast.error('Failed to delete'); }
  };

  const resetForm = () => {
    setFormData({ title: '', description: '', order: 0 });
    setEditMode(false);
    setCurrentItem(null);
  };

  return (
    <div>
      <div className="flex justify-between items-center mb-6">
        <div>
          <h2 className="text-2xl font-semibold">Visit Checklist</h2>
          <p className="text-sm text-muted-foreground">Define parameters for retail head store visit ratings (1-10 scale)</p>
        </div>
        <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) resetForm(); }}>
          <DialogTrigger asChild>
            <Button className="btn-primary" data-testid="add-checklist-item-btn">
              <Plus className="w-4 h-4 mr-2" />Add Parameter
            </Button>
          </DialogTrigger>
          <DialogContent data-testid="checklist-item-dialog">
            <DialogHeader>
              <DialogTitle>{editMode ? 'Edit Parameter' : 'Add Checklist Parameter'}</DialogTitle>
              <DialogDescription>Retail heads will rate stores on this parameter (1-10)</DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <Label>Parameter Title</Label>
                <Input value={formData.title} onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                  placeholder="e.g., Store Cleanliness" data-testid="checklist-title-input" />
              </div>
              <div>
                <Label>Description (Optional)</Label>
                <Textarea value={formData.description} onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  placeholder="Detailed instructions for what to check..." rows={2} data-testid="checklist-desc-input" />
              </div>
              <div>
                <Label>Display Order</Label>
                <Input type="number" min="0" value={formData.order}
                  onChange={(e) => setFormData({ ...formData, order: parseInt(e.target.value) || 0 })}
                  data-testid="checklist-order-input" />
              </div>
              <Button onClick={handleSave} className="w-full btn-primary" data-testid="save-checklist-btn">
                {editMode ? 'Update' : 'Add Parameter'}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>

      {items.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            <ClipboardCheck className="w-12 h-12 mx-auto mb-3 opacity-50" />
            <p>No checklist parameters defined yet</p>
            <p className="text-sm">Add parameters that retail heads will use to rate stores during visits</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {items.map((item, idx) => (
            <Card key={item.id} className="card-hover" data-testid={`checklist-item-${item.id}`}>
              <CardContent className="py-4">
                <div className="flex items-center gap-4">
                  <div className="text-muted-foreground">
                    <GripVertical className="w-4 h-4" />
                  </div>
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                      <span className="font-semibold">{item.title}</span>
                    </div>
                    {item.description && <p className="text-sm text-muted-foreground mt-1">{item.description}</p>}
                  </div>
                  <div className="flex gap-1">
                    <Button variant="ghost" size="sm" onClick={() => handleEdit(item)} data-testid={`edit-checklist-${item.id}`}>
                      <Edit className="w-4 h-4" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => handleDelete(item.id)} data-testid={`delete-checklist-${item.id}`}>
                      <Trash2 className="w-4 h-4 text-red-500" />
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
          <p className="text-xs text-muted-foreground text-center">{items.length} parameter{items.length !== 1 ? 's' : ''} — Retail heads rate each on a 1-10 scale</p>
        </div>
      )}
    </div>
  );
};

export default VisitChecklistManagement;
