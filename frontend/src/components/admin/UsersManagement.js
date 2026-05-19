import { useState, useMemo } from 'react';
import axios from 'axios';
import { useFetch } from '@/hooks/useFetch';
import { useConfirm } from '@/hooks/useConfirm';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Plus, Trash2, UserPlus, Edit, Shield } from 'lucide-react';
import BulkUploadUsers from '@/components/admin/BulkUploadUsers';
import Pagination from '@/components/ui/pagination-custom';
import { devLog } from '@/utils/logger';
import { UserCard } from '@/components/admin/CardComponents';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 10;

const UsersManagement = () => {
  const [open, setOpen] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [currentUser, setCurrentUser] = useState(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [searchTerm, setSearchTerm] = useState('');
  const [missingMobileOnly, setMissingMobileOnly] = useState(false);
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    role: 'manager',
    mobile: '',
    storeId: '',
    storeName: '',
    assignedStores: [],
    assignedRetailHeads: [],
  });

  const { data: users = [], refetch: refetchUsers } = useFetch(['admin', 'users'], '/admin/users', { staleTime: 30_000 });
  const { data: stores = [] } = useFetch(['admin', 'stores'], '/admin/stores', { staleTime: 60_000 });
  const { confirm, ConfirmDialog } = useConfirm();

  const headUsers = useMemo(() => users.filter(u => u.role === 'head'), [users]);

  const handleCreate = async () => {
    try {
      if (editMode) {
        await axios.put(`${API}/admin/users/${currentUser.id}`, formData);
        toast.success('User updated successfully');
      } else {
        await axios.post(`${API}/admin/users`, formData);
        toast.success('User created successfully');
      }
      setOpen(false);
      resetForm();
      refetchUsers();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to save user');
    }
  };

  const handleEdit = (user) => {
    setCurrentUser(user);
    setFormData({
      email: user.email,
      password: '',
      role: user.role,
      mobile: user.mobile || '',
      storeId: user.storeId || '',
      storeName: user.storeName || '',
      assignedStores: user.assignedStores || [],
      assignedRetailHeads: user.assignedRetailHeads || [],
    });
    setEditMode(true);
    setOpen(true);
  };

  const resetForm = () => {
    setFormData({
      email: '',
      password: '',
      role: 'manager',
      mobile: '',
      storeId: '',
      storeName: '',
      assignedStores: [],
      assignedRetailHeads: [],
    });
    setEditMode(false);
    setCurrentUser(null);
  };

  const handleDelete = async (userId) => {
    const ok = await confirm('Delete this user?', 'This action cannot be undone. All store references to this user will be cleaned up.');
    if (!ok) return;
    try {
      await axios.delete(`${API}/admin/users/${userId}`);
      toast.success('User deleted successfully');
      refetchUsers();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to delete user');
    }
  };

  const handleStoreChange = (storeId) => {
    const store = stores.find((s) => s.storeId === storeId);
    if (store) {
      setFormData({ ...formData, storeId: store.storeId, storeName: store.name });
    }
  };

  return (
  <>
    <div>
      <div className="flex justify-between items-center mb-6">
        <h2 className="text-2xl font-semibold">User Management</h2>
        <div className="flex space-x-2">
          <BulkUploadUsers onUploadComplete={refetchUsers} />
          <Dialog open={open} onOpenChange={(isOpen) => {
            setOpen(isOpen);
            if (!isOpen) resetForm();
          }}>
          <DialogTrigger asChild>
            <Button className="btn-primary" data-testid="create-user-button">
              <UserPlus className="w-4 h-4 mr-2" />
              Create User
            </Button>
          </DialogTrigger>
          <DialogContent data-testid="create-user-dialog">
            <DialogHeader>
              <DialogTitle>{editMode ? 'Edit User' : 'Create New User'}</DialogTitle>
              <DialogDescription>
                {editMode ? 'Update user information' : 'Add a new store manager or retail head'}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div>
                <Label>Email</Label>
                <Input
                  type="email"
                  value={formData.email}
                  onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                  placeholder="user@example.com"
                  data-testid="user-email-input"
                  disabled={editMode}
                />
              </div>
              <div>
                <Label>Password {editMode && '(leave empty to keep current)'}</Label>
                <Input
                  type="password"
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                  placeholder={editMode ? 'Enter new password or leave empty' : 'Enter password'}
                  data-testid="user-password-input"
                />
              </div>
              <div>
                <Label>Mobile Number {(['manager', 'manager_mobile', 'manager_accounts'].includes(formData.role)) && <span className="text-red-600">*</span>}</Label>
                <Input
                  type="tel"
                  value={formData.mobile}
                  // Strip everything that isn't a digit so paste-from-anywhere
                  // (`+91 98765 43210`, `+91-98765-43210`, etc.) lands clean
                  // for the backend. Backend `_normalize_mobile` does a final
                  // pass too, but doing it here gives instant visual feedback.
                  onChange={(e) => setFormData({ ...formData, mobile: e.target.value.replace(/\D/g, '').slice(-10) })}
                  placeholder="9876543210"
                  inputMode="numeric"
                  maxLength={10}
                  data-testid="user-mobile-input"
                />
                {(['manager', 'manager_mobile', 'manager_accounts'].includes(formData.role)) && (
                  <p className="text-[11px] text-amber-700 mt-1">
                    ⚠️ The Instagram bot routes customers to this manager's mobile via WhatsApp.
                    Update this number whenever the manager changes — old numbers reach customers otherwise.
                  </p>
                )}
              </div>
              <div>
                <Label>Role</Label>
                <Select value={formData.role} onValueChange={(value) => setFormData({ ...formData, role: value, assignedRetailHeads: [] })}>
                  <SelectTrigger data-testid="user-role-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="admin">Admin</SelectItem>
                    <SelectItem value="power_user">Power User</SelectItem>
                    <SelectItem value="crm">CRM</SelectItem>
                    <SelectItem value="manager">Store Manager</SelectItem>
                    <SelectItem value="manager_mobile">SM Mobile</SelectItem>
                    <SelectItem value="manager_accounts">SM Accounts</SelectItem>
                    <SelectItem value="promoter_incharge">Promoter Incharge</SelectItem>
                    <SelectItem value="head">Retail Head</SelectItem>
                    <SelectItem value="head_mobile">Retail Head Mobile</SelectItem>
                    <SelectItem value="head_marketing">Marketing Head</SelectItem>
                    <SelectItem value="head_accounts">Accounts Head</SelectItem>
                    <SelectItem value="po_manager">PO Manager</SelectItem>
                    <SelectItem value="vp_insta">VP Insta (Instagram Bot)</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              {formData.role === 'power_user' && (
                <div>
                  <Label>Assign Retail Heads</Label>
                  <p className="text-xs text-muted-foreground mb-2">Select one or more retail heads. The power user will see data from all stores under these heads.</p>
                  <div className="border rounded-md p-3 space-y-2 max-h-48 overflow-y-auto" data-testid="retail-head-checklist">
                    {headUsers.map((head) => {
                      const isChecked = (formData.assignedRetailHeads || []).includes(head.id);
                      return (
                        <label key={head.id} className="flex items-center gap-2 cursor-pointer hover:bg-muted/50 px-2 py-1 rounded">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => {
                              const current = formData.assignedRetailHeads || [];
                              const updated = isChecked
                                ? current.filter(id => id !== head.id)
                                : [...current, head.id];
                              setFormData({ ...formData, assignedRetailHeads: updated });
                            }}
                            className="rounded border-gray-300"
                            data-testid={`assign-head-${head.id}`}
                          />
                          <span className="text-sm">{head.email}</span>
                          {head.assignedStores?.length > 0 && (
                            <span className="text-xs text-muted-foreground ml-auto">{head.assignedStores.length} stores</span>
                          )}
                        </label>
                      );
                    })}
                    {users.filter(u => u.role === 'head').length === 0 && (
                      <p className="text-sm text-muted-foreground text-center py-2">No retail heads found</p>
                    )}
                  </div>
                  {formData.assignedRetailHeads?.length > 0 && (
                    <p className="text-xs text-green-600 mt-1">{formData.assignedRetailHeads.length} retail head(s) selected</p>
                  )}
                </div>
              )}
              {formData.role === 'manager' && (
                <div>
                  <Label>Assign Store</Label>
                  <Select value={formData.storeId} onValueChange={handleStoreChange}>
                    <SelectTrigger data-testid="user-store-select">
                      <SelectValue placeholder="Select a store" />
                    </SelectTrigger>
                    <SelectContent>
                      {stores.map((store) => (
                        <SelectItem key={store.id} value={store.storeId}>
                          {store.name} ({store.storeId})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              )}
              <Button onClick={handleCreate} className="w-full btn-primary" data-testid="submit-user-button">
                {editMode ? 'Update User' : 'Create User'}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
        </div>
      </div>

      {/* Search + filter toolbar */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input
          placeholder="Search users by email..."
          value={searchTerm}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            setCurrentPage(1);
          }}
          className="max-w-sm"
          data-testid="search-users-input"
        />
        <Button
          variant={missingMobileOnly ? 'default' : 'outline'}
          size="sm"
          onClick={() => { setMissingMobileOnly((v) => !v); setCurrentPage(1); }}
          data-testid="filter-missing-mobile"
        >
          {missingMobileOnly ? '✓ ' : '⚠ '}Missing mobile
        </Button>
        <Button
          variant="outline"
          size="sm"
          onClick={async () => {
            try {
              const r = await axios.get(`${API}/admin/users/export-csv`, { responseType: 'blob' });
              const url = window.URL.createObjectURL(new Blob([r.data], { type: 'text/csv' }));
              const a = document.createElement('a');
              a.href = url;
              a.download = `value_plus_users_${new Date().toISOString().split('T')[0]}.csv`;
              document.body.appendChild(a); a.click(); a.remove();
              window.URL.revokeObjectURL(url);
              toast.success('Users exported');
            } catch {
              toast.error('Export failed');
            }
          }}
          data-testid="export-users-csv"
        >
          ⬇ Export CSV
        </Button>
      </div>

      {(() => {
        const filteredUsers = users.filter(user => {
          if (!user.email.toLowerCase().includes(searchTerm.toLowerCase())) return false;
          if (missingMobileOnly && user.mobile) return false;
          return true;
        });
        const totalPages = Math.ceil(filteredUsers.length / ITEMS_PER_PAGE);
        const paginatedUsers = filteredUsers.slice(
          (currentPage - 1) * ITEMS_PER_PAGE,
          currentPage * ITEMS_PER_PAGE
        );

        return (
          <>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {paginatedUsers.map((user) => (
                <UserCard key={user.id} user={user} onEdit={handleEdit} onDelete={handleDelete} />
              ))}
            </div>
            
            <Pagination
              currentPage={currentPage}
              totalPages={totalPages}
              totalItems={filteredUsers.length}
              itemsPerPage={ITEMS_PER_PAGE}
              onPageChange={setCurrentPage}
            />
          </>
        );
      })()}
    </div>
    <ConfirmDialog />
  </>
  );
};

export default UsersManagement;
