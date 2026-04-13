import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { UserPlus, UserMinus, CheckCircle, XCircle, Loader2 } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PromoterRequests = () => {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(null);

  const fetchRequests = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/head/promoter-requests`); setRequests(r.data); }
    catch (err) { devLog('Failed to load requests:', err.message); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchRequests(); }, [fetchRequests]);

  const handleReview = async (id, action) => {
    setProcessing(id);
    try {
      await axios.post(`${API}/head/promoter-request-review?request_id=${id}&action=${action}`);
      toast.success(action === 'approve' ? 'Approved' : 'Rejected');
      fetchRequests();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setProcessing(null); }
  };

  if (loading) return null;
  if (requests.length === 0) return null;

  return (
    <Card className="border-yellow-200" data-testid="promoter-requests-card">
      <CardHeader>
        <CardTitle className="text-lg flex items-center gap-2">
          <UserPlus className="w-5 h-5 text-yellow-600" />
          Promoter Requests
          <span className="px-2 py-0.5 text-xs rounded-full bg-yellow-100 text-yellow-700">{requests.length}</span>
        </CardTitle>
        <CardDescription>Store managers requesting to add or remove promoters</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {requests.map(r => (
          <div key={r.id} className={`p-3 rounded-lg border ${r.action === 'add' ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
            <div className="flex items-start justify-between gap-3">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  {r.action === 'add' ? <UserPlus className="w-4 h-4 text-green-600" /> : <UserMinus className="w-4 h-4 text-red-500" />}
                  <span className="font-semibold">{r.action === 'add' ? 'Add' : 'Remove'}: {r.name}</span>
                </div>
                <div className="text-xs text-muted-foreground mt-1 space-y-0.5">
                  <p>Store: {r.storeName} ({r.storeId})</p>
                  {r.brand && <p>Brand: {r.brand} — {r.category}</p>}
                  {r.mobile && <p>Mobile: {r.mobile}</p>}
                  {r.reason && <p>Reason: {r.reason}</p>}
                  <p>Requested by: {r.requestedBy}</p>
                </div>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" className="border-red-300 text-red-700 hover:bg-red-50"
                  disabled={processing === r.id} onClick={() => handleReview(r.id, 'reject')}>
                  <XCircle className="w-3 h-3 mr-1" />Reject
                </Button>
                <Button size="sm" className="bg-green-600 hover:bg-green-700"
                  disabled={processing === r.id} onClick={() => handleReview(r.id, 'approve')}>
                  {processing === r.id ? <Loader2 className="w-3 h-3 mr-1 animate-spin" /> : <CheckCircle className="w-3 h-3 mr-1" />}
                  Approve
                </Button>
              </div>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
};

export default PromoterRequests;
