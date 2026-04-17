import { useState } from 'react';
import axios from 'axios';
import { useQuery } from '@tanstack/react-query';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Switch } from '@/components/ui/switch';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Edit, ClipboardCheck, GripVertical, Camera } from 'lucide-react';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const HEAD_TYPES = [
  { key: 'head', label: 'Retail Head' },
  { key: 'head_mobile', label: 'RH Mobile' },
  { key: 'head_marketing', label: 'Marketing Head' },
  { key: 'head_accounts', label: 'Accounts Head' },
];

const VisitChecklistManagement = () => {
  const [activeTab, setActiveTab] = useState('head');
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentItem, setCurrentItem] = useState(null);
  const [formData, setFormData] = useState({ title: '', description: '', order: 0, photoRequired: false });

  const { data: items = [], refetch: fetchItems } = useQuery({
    queryKey: ['admin', 'visit-checklist', activeTab],
    queryFn: async () => { const { data } = await axios.get(`${API}/admin/visit-checklist?head_type=${activeTab}`); return data; },
    staleTime: 30_000,
  });
  const { confirm, ConfirmDialog } = useConfirm();

  const handleSave = async () => {
    if (!formData.title.trim()) { toast.error('Title is required'); return; }
    try {
      const payload = { ...formData, headType: activeTab, order: editMode ? formData.order : items.length };
      if (editMode) {
        await axios.put(`${API}/admin/visit-checklist/${currentItem.id}`, payload);
        toast.success('Item updated');
      } else {
        await axios.post(`${API}/admin/visit-checklist`, payload);
        toast.success('Item created');
      }
      setOpen(false);
      resetForm();
      fetchItems();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed to save'); }
  };

  const handleEdit = (item) => {
    setCurrentItem(item);
    setFormData({ title: item.title, description: item.description || '', order: item.order || 0, photoRequired: item.photoRequired || false });
    setEditMode(true);
    setOpen(true);
  };

  const handleDelete = async (id) => {
    const ok = await confirm('Delete this checklist item?', 'This will permanently remove this item from the checklist.');
    if (!ok) return;
    try {
      await axios.delete(`${API}/admin/visit-checklist/${id}`);
      toast.success('Deleted');
      fetchItems();
    } catch (e) { toast.error('Failed to delete'); }
  };

  const resetForm = () => {
    setFormData({ title: '', description: '', order: 0, photoRequired: false });
    setEditMode(false);
    setCurrentItem(null);
  };

  const activeLabel = HEAD_TYPES.find(h => h.key === activeTab)?.label || 'Retail Head';

  return (
  <>
    <div>
      <div className="flex justify-between items-center mb-6">
        <div>
          <h2 className="text-2xl font-semibold">Visit Checklist</h2>
          <p className="text-sm text-muted-foreground">Define checklist parameters per head type (1-10 rating scale)</p>
        </div>
        <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) resetForm(); }}>
          <DialogTrigger asChild>
            <Button className="btn-primary" data-testid="add-checklist-item-btn">
              <Plus className="w-4 h-4 mr-2" />Add to {activeLabel}
            </Button>
          </DialogTrigger>
          <DialogContent data-testid="checklist-item-dialog">
            <DialogHeader>
              <DialogTitle>{editMode ? 'Edit Parameter' : `Add Parameter — ${activeLabel}`}</DialogTitle>
              <DialogDescription>This parameter will appear in the {activeLabel}'s visit checklist</DialogDescription>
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
                  placeholder="Detailed instructions..." rows={2} data-testid="checklist-desc-input" />
              </div>
              <div className="flex items-center justify-between">
                <div>
                  <Label>Photo Required</Label>
                  <p className="text-xs text-muted-foreground">Head must upload a photo for this parameter</p>
                </div>
                <Switch checked={formData.photoRequired}
                  onCheckedChange={(checked) => setFormData({ ...formData, photoRequired: checked })}
                  data-testid="checklist-photo-required" />
              </div>
              <div>
                <Label>Display Order</Label>
                <Input type="number" min="0" value={formData.order}
                  onChange={(e) => setFormData({ ...formData, order: parseInt(e.target.value) || 0 })} />
              </div>
              <Button onClick={handleSave} className="w-full btn-primary" data-testid="save-checklist-btn">
                {editMode ? 'Update' : 'Add Parameter'}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>

      {/* Head Type Tabs */}
      <div className="flex space-x-1 border-b mb-6">
        {HEAD_TYPES.map(ht => (
          <button key={ht.key} onClick={() => setActiveTab(ht.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              activeTab === ht.key
                ? 'border-primary text-primary'
                : 'border-transparent text-muted-foreground hover:text-foreground'
            }`}
            data-testid={`checklist-tab-${ht.key}`}>
            {ht.label}
            {items.length > 0 && activeTab === ht.key && (
              <span className="ml-2 px-1.5 py-0.5 text-xs rounded-full bg-primary/10">{items.length}</span>
            )}
          </button>
        ))}
      </div>

      {/* Items List */}
      {items.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            <ClipboardCheck className="w-12 h-12 mx-auto mb-3 opacity-50" />
            <p>No checklist items for <strong>{activeLabel}</strong></p>
            <p className="text-sm mt-1">Add parameters that {activeLabel}s will rate during store visits</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {items.map((item, idx) => (
            <Card key={item.id} className="card-hover" data-testid={`checklist-item-${item.id}`}>
              <CardContent className="py-4">
                <div className="flex items-center gap-4">
                  <div className="text-muted-foreground"><GripVertical className="w-4 h-4" /></div>
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                      <span className="font-semibold">{item.title}</span>
                    </div>
                    {item.description && <p className="text-sm text-muted-foreground mt-1">{item.description}</p>}
                    {item.photoRequired && <span className="inline-flex items-center gap-1 text-xs text-blue-600 mt-1"><Camera className="w-3 h-3" />Photo required</span>}
                  </div>
                  <div className="flex gap-1">
                    <Button variant="ghost" size="sm" onClick={() => handleEdit(item)}><Edit className="w-4 h-4" /></Button>
                    <Button variant="ghost" size="sm" onClick={() => handleDelete(item.id)}><Trash2 className="w-4 h-4 text-red-500" /></Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
          <p className="text-xs text-muted-foreground text-center">{items.length} parameter{items.length !== 1 ? 's' : ''} for {activeLabel}</p>
        </div>
      )}
    </div>
    <ConfirmDialog />
  </>
  );
};

export default VisitChecklistManagement;
