import { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, Store as StoreIcon, Edit, MapPin } from 'lucide-react';
import BulkUploadStores from '@/components/admin/BulkUploadStores';
import BulkUpdateCoordinates from '@/components/admin/BulkUpdateCoordinates';
import Pagination from '@/components/ui/pagination-custom';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 10;

const StoresManagement = () => {
  const [stores, setStores] = useState([]);
  const [retailHeads, setRetailHeads] = useState([]);
  const [allHeads, setAllHeads] = useState([]);
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentStore, setCurrentStore] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [formData, setFormData] = useState({
    storeId: '',
    name: '',
    retailHeadId: '',
    retailHeadMobileId: '',
    marketingHeadId: '',
    accountsHeadId: '',
    storeManagerMobileId: '',
    storeAccountsId: '',
    latitude: '',
    longitude: '',
  });

  useEffect(() => {
    fetchStores();
    fetchRetailHeads();
  }, []);

  const fetchStores = async () => {
    try {
      const response = await axios.get(`${API}/admin/stores`);
      setStores(response.data);
    } catch (error) {
      devLog('Failed to load stores:', error.message);
    }
  };

  const fetchRetailHeads = async () => {
    try {
      const response = await axios.get(`${API}/admin/users`);
      const users = response.data;
      setRetailHeads(users.filter((u) => u.role === 'head'));
      setAllHeads(users.filter((u) => ['head', 'head_mobile', 'head_marketing', 'head_accounts', 'manager_mobile', 'manager_accounts'].includes(u.role)));
    } catch (error) {
      devLog('Failed to load heads:', error.message);
    }
  };

  const handleCreate = async () => {
    try {
      const payload = {
        ...formData,
        latitude: formData.latitude ? parseFloat(formData.latitude) : null,
        longitude: formData.longitude ? parseFloat(formData.longitude) : null,
      };
      if (editMode) {
        await axios.put(`${API}/admin/stores/${currentStore.id}`, payload);
        toast.success('Store updated successfully');
      } else {
        await axios.post(`${API}/admin/stores`, payload);
        toast.success('Store created successfully');
      }
      setOpen(false);
      resetForm();
      fetchStores();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to save store');
    }
  };

  const handleEdit = (store) => {
    setCurrentStore(store);
    setFormData({
      storeId: store.storeId,
      name: store.name,
      retailHeadId: store.retailHeadId,
      retailHeadMobileId: store.retailHeadMobileId || '',
      marketingHeadId: store.marketingHeadId || '',
      accountsHeadId: store.accountsHeadId || '',
      storeManagerMobileId: store.storeManagerMobileId || '',
      storeAccountsId: store.storeAccountsId || '',
      latitude: store.latitude || '',
      longitude: store.longitude || '',
    });
    setEditMode(true);
    setOpen(true);
  };

  const resetForm = () => {
    setFormData({ storeId: '', name: '', retailHeadId: '', retailHeadMobileId: '', marketingHeadId: '', accountsHeadId: '', storeManagerMobileId: '', storeAccountsId: '', latitude: '', longitude: '' });
    setEditMode(false);
    setCurrentStore(null);
  };

  const handleDelete = async (storeId) => {
    if (!window.confirm('Are you sure you want to delete this store?')) return;
    try {
      await axios.delete(`${API}/admin/stores/${storeId}`);
      toast.success('Store deleted successfully');
      fetchStores();
    } catch (error) {
      toast.error('Failed to delete store');
    }
  };

  const headsByRole = useMemo(() => ({
    head: allHeads.filter(h => h.role === 'head'),
    head_mobile: allHeads.filter(h => h.role === 'head_mobile'),
    head_marketing: allHeads.filter(h => h.role === 'head_marketing'),
    head_accounts: allHeads.filter(h => h.role === 'head_accounts'),
    manager_mobile: allHeads.filter(h => h.role === 'manager_mobile'),
    manager_accounts: allHeads.filter(h => h.role === 'manager_accounts'),
  }), [allHeads]);

  return (
    <div>
      <div className="flex justify-between items-center mb-6">
        <h2 className="text-2xl font-semibold">Store Management</h2>
        <div className="flex space-x-2">
          <BulkUpdateCoordinates onUploadComplete={fetchStores} />
          <BulkUploadStores onUploadComplete={fetchStores} />
          <Dialog open={open} onOpenChange={(isOpen) => {
            setOpen(isOpen);
            if (!isOpen) resetForm();
          }}>
          <DialogTrigger asChild>
            <Button className="btn-primary" data-testid="create-store-button">
              <StoreIcon className="w-4 h-4 mr-2" />
              Create Store
            </Button>
          </DialogTrigger>
          <DialogContent data-testid="create-store-dialog">
            <DialogHeader>
              <DialogTitle>{editMode ? 'Edit Store' : 'Create New Store'}</DialogTitle>
              <DialogDescription>
                {editMode ? 'Update store information' : 'Add a store and assign to a retail head'}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <Label>Store ID</Label>
                <Input
                  value={formData.storeId}
                  onChange={(e) => setFormData({ ...formData, storeId: e.target.value })}
                  placeholder="e.g., STR001"
                  data-testid="store-id-input"
                  disabled={editMode}
                />
              </div>
              <div>
                <Label>Store Name</Label>
                <Input
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  placeholder="e.g., Downtown Store"
                  data-testid="store-name-input"
                />
              </div>
              <div>
                <Label>Assign Retail Head *</Label>
                <Select value={formData.retailHeadId} onValueChange={(value) => setFormData({ ...formData, retailHeadId: value })}>
                  <SelectTrigger data-testid="store-retail-head-select">
                    <SelectValue placeholder="Select retail head" />
                  </SelectTrigger>
                  <SelectContent>
                    {headsByRole.head.map((head) => (
                      <SelectItem key={head.id} value={head.id}>{head.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Retail Head Mobile <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Select value={formData.retailHeadMobileId || 'none'} onValueChange={(v) => setFormData({ ...formData, retailHeadMobileId: v === 'none' ? '' : v })}>
                  <SelectTrigger data-testid="store-head-mobile-select"><SelectValue placeholder="None" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {headsByRole.head_mobile.map(h => (
                      <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Marketing Head <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Select value={formData.marketingHeadId || 'none'} onValueChange={(v) => setFormData({ ...formData, marketingHeadId: v === 'none' ? '' : v })}>
                  <SelectTrigger data-testid="store-marketing-head-select"><SelectValue placeholder="None" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {headsByRole.head_marketing.map(h => (
                      <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Accounts Head <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Select value={formData.accountsHeadId || 'none'} onValueChange={(v) => setFormData({ ...formData, accountsHeadId: v === 'none' ? '' : v })}>
                  <SelectTrigger data-testid="store-accounts-head-select"><SelectValue placeholder="None" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {headsByRole.head_accounts.map(h => (
                      <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="border-t pt-3 mt-3">
                <p className="text-xs font-semibold uppercase text-muted-foreground mb-2">Store Manager Roles</p>
              </div>
              <div>
                <Label>SM Mobile <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Select value={formData.storeManagerMobileId || 'none'} onValueChange={(v) => setFormData({ ...formData, storeManagerMobileId: v === 'none' ? '' : v })}>
                  <SelectTrigger data-testid="store-sm-mobile-select"><SelectValue placeholder="None" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {headsByRole.manager_mobile.map(h => (
                      <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>SM Accounts <span className="text-muted-foreground text-xs">(optional)</span></Label>
                <Select value={formData.storeAccountsId || 'none'} onValueChange={(v) => setFormData({ ...formData, storeAccountsId: v === 'none' ? '' : v })}>
                  <SelectTrigger data-testid="store-sm-accounts-select"><SelectValue placeholder="None" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    {headsByRole.manager_accounts.map(h => (
                      <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="border-t pt-4 mt-4">
                <div className="flex items-center gap-2 mb-3">
                  <MapPin className="w-4 h-4 text-muted-foreground" />
                  <Label className="text-sm font-medium">Store Location (for geo-fencing)</Label>
                </div>
                <p className="text-xs text-muted-foreground mb-3">
                  Managers must be within 100 meters of this location to submit tasks
                </p>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <Label className="text-xs">Latitude</Label>
                    <Input
                      type="number"
                      step="any"
                      value={formData.latitude}
                      onChange={(e) => setFormData({ ...formData, latitude: e.target.value })}
                      placeholder="e.g., 26.8467"
                      data-testid="store-latitude-input"
                    />
                  </div>
                  <div>
                    <Label className="text-xs">Longitude</Label>
                    <Input
                      type="number"
                      step="any"
                      value={formData.longitude}
                      onChange={(e) => setFormData({ ...formData, longitude: e.target.value })}
                      placeholder="e.g., 80.9462"
                      data-testid="store-longitude-input"
                    />
                  </div>
                </div>
              </div>
              <Button onClick={handleCreate} className="w-full btn-primary" data-testid="submit-store-button">
                {editMode ? 'Update Store' : 'Create Store'}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
        </div>
      </div>

      {/* Search */}
      <div className="mb-4">
        <Input
          placeholder="Search stores by name or ID..."
          value={searchTerm}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            setCurrentPage(1);
          }}
          className="max-w-sm"
          data-testid="search-stores-input"
        />
      </div>

      {(() => {
        const filteredStores = stores.filter(store => 
          store.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
          store.storeId.toLowerCase().includes(searchTerm.toLowerCase())
        );
        const totalPages = Math.ceil(filteredStores.length / ITEMS_PER_PAGE);
        const paginatedStores = filteredStores.slice(
          (currentPage - 1) * ITEMS_PER_PAGE,
          currentPage * ITEMS_PER_PAGE
        );

        return (
          <>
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
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleEdit(store)}
                          data-testid={`edit-store-${store.id}`}
                        >
                          <Edit className="w-4 h-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleDelete(store.id)}
                          data-testid={`delete-store-${store.id}`}
                        >
                          <Trash2 className="w-4 h-4 text-red-500" />
                        </Button>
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
                    {store.latitude && store.longitude ? (
                      <div className="flex items-center gap-1 mt-2 text-xs text-green-600">
                        <MapPin className="w-3 h-3" />
                        <span>Geo-fencing enabled</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-1 mt-2 text-xs text-yellow-600">
                        <MapPin className="w-3 h-3" />
                        <span>No location set</span>
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
            
            <Pagination
              currentPage={currentPage}
              totalPages={totalPages}
              totalItems={filteredStores.length}
              itemsPerPage={ITEMS_PER_PAGE}
              onPageChange={setCurrentPage}
            />
          </>
        );
      })()}
    </div>
  );
};

export default StoresManagement;
