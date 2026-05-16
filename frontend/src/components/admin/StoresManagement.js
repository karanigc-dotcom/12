import { useState, useMemo } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { toast } from 'sonner';
import { Plus, Trash2, Store as StoreIcon, Edit, MapPin } from 'lucide-react';
import BulkUploadStores from '@/components/admin/BulkUploadStores';
import BulkUpdateCoordinates from '@/components/admin/BulkUpdateCoordinates';
import BulkUpdateMapsLinks from '@/components/admin/BulkUpdateMapsLinks';
import Pagination from '@/components/ui/pagination-custom';
import StoreFormDialog from './StoreFormDialog';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 10;

const EMPTY_FORM = { storeId: '', name: '', retailHeadId: '', retailHeadMobileId: '', marketingHeadId: '', accountsHeadId: '', storeManagerMobileId: '', storeAccountsId: '', latitude: '', longitude: '' };

const StoresManagement = () => {
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentStore, setCurrentStore] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [formData, setFormData] = useState(EMPTY_FORM);

  const { data: stores = [], refetch: refetchStores } = useFetch(['admin', 'stores'], '/admin/stores', { staleTime: 60_000 });
  const { data: allUsersRaw = [] } = useFetch(['admin', 'users'], '/admin/users', { staleTime: 60_000 });
  const allHeads = useMemo(() => allUsersRaw.filter(u => ['head', 'head_mobile', 'head_marketing', 'head_accounts', 'manager_mobile', 'manager_accounts'].includes(u.role)), [allUsersRaw]);
  const { confirm, ConfirmDialog } = useConfirm();

  const handleCreate = async () => {
    try {
      const payload = { ...formData, latitude: formData.latitude ? parseFloat(formData.latitude) : null, longitude: formData.longitude ? parseFloat(formData.longitude) : null };
      if (editMode) { await axios.put(`${API}/admin/stores/${currentStore.id}`, payload); toast.success('Store updated'); }
      else { await axios.post(`${API}/admin/stores`, payload); toast.success('Store created'); }
      setOpen(false); resetForm(); refetchStores();
    } catch (err) { toast.error(err.response?.data?.detail || 'Failed to save store'); }
  };

  const handleEdit = (store) => {
    setCurrentStore(store);
    setFormData({
      storeId: store.storeId, name: store.name, retailHeadId: store.retailHeadId,
      retailHeadMobileId: store.retailHeadMobileId || '', marketingHeadId: store.marketingHeadId || '',
      accountsHeadId: store.accountsHeadId || '', storeManagerMobileId: store.storeManagerMobileId || '',
      storeAccountsId: store.storeAccountsId || '', latitude: store.latitude || '', longitude: store.longitude || '',
    });
    setEditMode(true); setOpen(true);
  };

  const resetForm = () => { setFormData(EMPTY_FORM); setEditMode(false); setCurrentStore(null); };

  const handleDelete = async (storeId) => {
    const ok = await confirm('Delete this store?', 'This will remove the store and clean up all head/manager assignments. Active promoters must be deactivated first.');
    if (!ok) return;
    try { await axios.delete(`${API}/admin/stores/${storeId}`); toast.success('Store deleted'); refetchStores(); }
    catch (err) { toast.error(err.response?.data?.detail || 'Failed to delete store'); }
  };

  const headsByRole = useMemo(() => ({
    head: allHeads.filter(h => h.role === 'head'),
    head_mobile: allHeads.filter(h => h.role === 'head_mobile'),
    head_marketing: allHeads.filter(h => h.role === 'head_marketing'),
    head_accounts: allHeads.filter(h => h.role === 'head_accounts'),
    manager_mobile: allHeads.filter(h => h.role === 'manager_mobile'),
    manager_accounts: allHeads.filter(h => h.role === 'manager_accounts'),
  }), [allHeads]);

  const filteredStores = useMemo(() =>
    stores.filter(s => s.name.toLowerCase().includes(searchTerm.toLowerCase()) || s.storeId.toLowerCase().includes(searchTerm.toLowerCase())),
    [stores, searchTerm]
  );
  const totalPages = Math.ceil(filteredStores.length / ITEMS_PER_PAGE);
  const paginatedStores = filteredStores.slice((currentPage - 1) * ITEMS_PER_PAGE, currentPage * ITEMS_PER_PAGE);

  return (
  <>
    <div>
      <div className="flex justify-between items-center mb-6">
        <h2 className="text-2xl font-semibold">Store Management</h2>
        <div className="flex space-x-2">
          <BulkUpdateCoordinates onUploadComplete={refetchStores} />
          <BulkUpdateMapsLinks onUploadComplete={refetchStores} />
          <BulkUploadStores onUploadComplete={refetchStores} />
          <Button className="btn-primary" onClick={() => setOpen(true)} data-testid="create-store-button">
            <StoreIcon className="w-4 h-4 mr-2" />Create Store
          </Button>
        </div>
      </div>

      <div className="mb-4">
        <Input placeholder="Search stores by name or ID..." value={searchTerm}
          onChange={(e) => { setSearchTerm(e.target.value); setCurrentPage(1); }}
          className="max-w-sm" data-testid="search-stores-input" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {paginatedStores.map((store) => (
          <Card key={store.id} className="card-hover" data-testid={`store-card-${store.id}`}>
            <CardHeader>
              <div className="flex items-start justify-between">
                <div>
                  <CardTitle className="text-base">{store.name}</CardTitle>
                  <CardDescription className="text-xs mt-1">ID: {store.storeId}</CardDescription>
                </div>
                <div className="flex space-x-1">
                  <Button variant="ghost" size="sm" onClick={() => handleEdit(store)} data-testid={`edit-store-${store.id}`}><Edit className="w-4 h-4" /></Button>
                  <Button variant="ghost" size="sm" onClick={() => handleDelete(store.id)} data-testid={`delete-store-${store.id}`}><Trash2 className="w-4 h-4 text-red-500" /></Button>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="space-y-1 text-sm text-muted-foreground">
                <p>Retail Head: {store.retailHeadName || <span className="text-yellow-600">None</span>}</p>
                {store.retailHeadMobileName && <p>RH Mobile: {store.retailHeadMobileName}</p>}
                {store.accountsHeadName && <p>Accounts Head: {store.accountsHeadName}</p>}
                {store.marketingHeadName && <p>Marketing Head: {store.marketingHeadName}</p>}
                {store.storeManagerMobileName && <p>SM Mobile: {store.storeManagerMobileName}</p>}
                {store.storeAccountsName && <p>SM Accounts: {store.storeAccountsName}</p>}
              </div>
              <div className={`flex items-center gap-1 mt-2 text-xs ${store.latitude && store.longitude ? 'text-green-600' : 'text-yellow-600'}`}>
                <MapPin className="w-3 h-3" />
                <span>{store.latitude && store.longitude ? 'Geo-fencing enabled' : 'No location set'}</span>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Pagination currentPage={currentPage} totalPages={totalPages} totalItems={filteredStores.length}
        itemsPerPage={ITEMS_PER_PAGE} onPageChange={setCurrentPage} />

      <StoreFormDialog open={open} onOpenChange={(isOpen) => { setOpen(isOpen); if (!isOpen) resetForm(); }}
        editMode={editMode} formData={formData} setFormData={setFormData}
        headsByRole={headsByRole} onSubmit={handleCreate} />
    </div>
    <ConfirmDialog />
  </>
  );
};

export default StoresManagement;
