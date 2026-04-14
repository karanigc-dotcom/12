import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { MapPin } from 'lucide-react';

const HeadSelect = ({ label, value, onChange, options, testId, optional = true }) => (
  <div>
    <Label>{label} {optional && <span className="text-muted-foreground text-xs">(optional)</span>}</Label>
    <Select value={value || 'none'} onValueChange={(v) => onChange(v === 'none' ? '' : v)}>
      <SelectTrigger data-testid={testId}><SelectValue placeholder="None" /></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">None</SelectItem>
        {options.map(h => <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>)}
      </SelectContent>
    </Select>
  </div>
);

const StoreFormDialog = ({ open, onOpenChange, editMode, formData, setFormData, headsByRole, onSubmit }) => (
  <Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent data-testid="create-store-dialog">
      <DialogHeader>
        <DialogTitle>{editMode ? 'Edit Store' : 'Create New Store'}</DialogTitle>
        <DialogDescription>{editMode ? 'Update store information' : 'Add a store and assign to a retail head'}</DialogDescription>
      </DialogHeader>
      <div className="space-y-4">
        <div>
          <Label>Store ID</Label>
          <Input value={formData.storeId} onChange={(e) => setFormData({ ...formData, storeId: e.target.value })}
            placeholder="e.g., STR001" data-testid="store-id-input" disabled={editMode} />
        </div>
        <div>
          <Label>Store Name</Label>
          <Input value={formData.name} onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            placeholder="e.g., Downtown Store" data-testid="store-name-input" />
        </div>
        <div>
          <Label>Assign Retail Head *</Label>
          <Select value={formData.retailHeadId} onValueChange={(value) => setFormData({ ...formData, retailHeadId: value })}>
            <SelectTrigger data-testid="store-retail-head-select"><SelectValue placeholder="Select retail head" /></SelectTrigger>
            <SelectContent>
              {headsByRole.head.map((head) => <SelectItem key={head.id} value={head.id}>{head.email}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <HeadSelect label="Retail Head Mobile" value={formData.retailHeadMobileId}
          onChange={(v) => setFormData({ ...formData, retailHeadMobileId: v })}
          options={headsByRole.head_mobile} testId="store-head-mobile-select" />
        <HeadSelect label="Marketing Head" value={formData.marketingHeadId}
          onChange={(v) => setFormData({ ...formData, marketingHeadId: v })}
          options={headsByRole.head_marketing} testId="store-marketing-head-select" />
        <HeadSelect label="Accounts Head" value={formData.accountsHeadId}
          onChange={(v) => setFormData({ ...formData, accountsHeadId: v })}
          options={headsByRole.head_accounts} testId="store-accounts-head-select" />

        <div className="border-t pt-3 mt-3">
          <p className="text-xs font-semibold uppercase text-muted-foreground mb-2">Store Manager Roles</p>
        </div>
        <HeadSelect label="SM Mobile" value={formData.storeManagerMobileId}
          onChange={(v) => setFormData({ ...formData, storeManagerMobileId: v })}
          options={headsByRole.manager_mobile} testId="store-sm-mobile-select" />
        <HeadSelect label="SM Accounts" value={formData.storeAccountsId}
          onChange={(v) => setFormData({ ...formData, storeAccountsId: v })}
          options={headsByRole.manager_accounts} testId="store-sm-accounts-select" />

        <div className="border-t pt-4 mt-4">
          <div className="flex items-center gap-2 mb-3">
            <MapPin className="w-4 h-4 text-muted-foreground" />
            <Label className="text-sm font-medium">Store Location (for geo-fencing)</Label>
          </div>
          <p className="text-xs text-muted-foreground mb-3">Managers must be within 100 meters of this location to submit tasks</p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label className="text-xs">Latitude</Label>
              <Input type="number" step="any" value={formData.latitude}
                onChange={(e) => setFormData({ ...formData, latitude: e.target.value })}
                placeholder="e.g., 26.8467" data-testid="store-latitude-input" />
            </div>
            <div>
              <Label className="text-xs">Longitude</Label>
              <Input type="number" step="any" value={formData.longitude}
                onChange={(e) => setFormData({ ...formData, longitude: e.target.value })}
                placeholder="e.g., 80.9462" data-testid="store-longitude-input" />
            </div>
          </div>
        </div>
        <Button onClick={onSubmit} className="w-full btn-primary" data-testid="submit-store-button">
          {editMode ? 'Update Store' : 'Create Store'}
        </Button>
      </div>
    </DialogContent>
  </Dialog>
);

export default StoreFormDialog;
