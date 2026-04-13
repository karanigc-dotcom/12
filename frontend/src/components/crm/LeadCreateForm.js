import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { toast } from 'sonner';
import { PlusCircle, Loader2 } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const SOURCES = ['Walk-in', 'Paper', 'Campaign', 'Reference', 'Other'];
const PRIORITIES = ['Hot', 'Warm', 'Cold'];

const LeadCreateForm = () => {
  const [stores, setStores] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    customerName: '', mobileNumber: '', alternateNumber: '', productInterested: '',
    leadSource: 'Walk-in', city: '', area: '', assignedStoreId: '', notes: '',
    priority: 'Warm', expectedClosureDate: '',
  });

  const fetchStores = useCallback(async () => {
    try {
      const res = await axios.get(`${API}/leads/filter-options`);
      setStores(Array.isArray(res.data?.stores) ? res.data.stores : []);
    } catch (err) {
      devLog('Failed to load stores:', err.message);
    }
  }, []);

  useEffect(() => { fetchStores(); }, [fetchStores]);

  const handleChange = (field, value) => setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.mobileNumber) { toast.error('Mobile number is mandatory'); return; }
    if (!form.assignedStoreId) { toast.error('Please select a store'); return; }
    setSubmitting(true);
    try {
      const res = await axios.post(`${API}/leads/create`, form);
      if (res.data.success) {
        toast.success(`Lead created! AI Score: ${res.data.lead?.aiScore?.temperature || 'Scoring...'}`);
        setForm({
          customerName: '', mobileNumber: '', alternateNumber: '', productInterested: '',
          leadSource: 'Walk-in', city: '', area: '', assignedStoreId: '', notes: '',
          priority: 'Warm', expectedClosureDate: '',
        });
      }
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create lead');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card className="max-w-2xl mx-auto">
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><PlusCircle className="w-5 h-5 text-primary" />Create New Lead</CardTitle>
        <CardDescription>Fill in the customer details. AI will auto-score on submit.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <Label>Customer Name *</Label>
              <Input value={form.customerName} onChange={(e) => handleChange('customerName', e.target.value)} required data-testid="lead-customer-name" />
            </div>
            <div className="space-y-1.5">
              <Label>Mobile Number *</Label>
              <Input value={form.mobileNumber} onChange={(e) => handleChange('mobileNumber', e.target.value)} required data-testid="lead-mobile" />
            </div>
            <div className="space-y-1.5">
              <Label>Alternate Number</Label>
              <Input value={form.alternateNumber} onChange={(e) => handleChange('alternateNumber', e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Product Interested</Label>
              <Input value={form.productInterested} onChange={(e) => handleChange('productInterested', e.target.value)} data-testid="lead-product" />
            </div>
            <div className="space-y-1.5">
              <Label>Lead Source</Label>
              <Select value={form.leadSource} onValueChange={(v) => handleChange('leadSource', v)}>
                <SelectTrigger data-testid="lead-source"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {SOURCES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Priority</Label>
              <Select value={form.priority} onValueChange={(v) => handleChange('priority', v)}>
                <SelectTrigger data-testid="lead-priority"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {PRIORITIES.map((p) => <SelectItem key={p} value={p}>{p}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>City</Label>
              <Input value={form.city} onChange={(e) => handleChange('city', e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Area</Label>
              <Input value={form.area} onChange={(e) => handleChange('area', e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label>Assigned Store *</Label>
              <Select value={form.assignedStoreId} onValueChange={(v) => handleChange('assignedStoreId', v)}>
                <SelectTrigger data-testid="lead-store"><SelectValue placeholder="Select store" /></SelectTrigger>
                <SelectContent>
                  {stores.map((s) => <SelectItem key={s.storeId} value={s.storeId}>{s.name || s.storeId}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Expected Closure Date</Label>
              <Input type="date" value={form.expectedClosureDate} onChange={(e) => handleChange('expectedClosureDate', e.target.value)} data-testid="lead-closure-date" />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label>Notes / Query</Label>
            <Textarea value={form.notes} onChange={(e) => handleChange('notes', e.target.value)} rows={3} data-testid="lead-notes" />
          </div>
          <Button type="submit" className="w-full" disabled={submitting} data-testid="lead-submit-btn">
            {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Creating & AI Scoring...</> : 'Create Lead'}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
};

export default LeadCreateForm;
