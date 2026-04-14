import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Copy, Key } from 'lucide-react';
import { toast } from 'sonner';

export const CreatedCredentialsDialog = ({ createdCreds, onClose }) => (
  <Dialog open={!!createdCreds} onOpenChange={onClose}>
    <DialogContent>
      <DialogHeader><DialogTitle>Promoter Created!</DialogTitle>
        <DialogDescription>Share these credentials with {createdCreds?.name}</DialogDescription></DialogHeader>
      <div className="space-y-3 p-4 bg-green-50 rounded-lg border border-green-200">
        <div className="flex justify-between items-center">
          <div><Label className="text-xs text-muted-foreground">Login ID</Label>
            <p className="font-mono font-bold">{createdCreds?.loginId}</p></div>
          <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard.writeText(createdCreds?.loginId || ''); toast.success('Copied'); }}>
            <Copy className="w-4 h-4" /></Button>
        </div>
        <div className="flex justify-between items-center">
          <div><Label className="text-xs text-muted-foreground">Password</Label>
            <p className="font-mono font-bold">{createdCreds?.password}</p></div>
          <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard.writeText(createdCreds?.password || ''); toast.success('Copied'); }}>
            <Copy className="w-4 h-4" /></Button>
        </div>
      </div>
      <Button onClick={onClose} className="w-full">Done</Button>
    </DialogContent>
  </Dialog>
);

export const ResetPasswordDialog = ({ resetTarget, onClose, newPassword, setNewPassword, onReset }) => (
  <Dialog open={!!resetTarget} onOpenChange={onClose}>
    <DialogContent>
      <DialogHeader><DialogTitle>Reset Password</DialogTitle>
        <DialogDescription>{resetTarget?.name} ({resetTarget?.email})</DialogDescription></DialogHeader>
      <div className="space-y-3">
        <div><Label>New Password</Label>
          <Input type="text" value={newPassword} onChange={e => setNewPassword(e.target.value)} placeholder="Enter new password" /></div>
        <Button onClick={onReset} className="w-full btn-primary">Reset Password</Button>
      </div>
    </DialogContent>
  </Dialog>
);

export const SetCredentialsDialog = ({ credTarget, onClose, credForm, setCredForm, onSet }) => (
  <Dialog open={!!credTarget} onOpenChange={onClose}>
    <DialogContent>
      <DialogHeader><DialogTitle>Set Login Credentials</DialogTitle>
        <DialogDescription>{credTarget?.name} — {credTarget?.brand} ({credTarget?.storeName})</DialogDescription></DialogHeader>
      <div className="space-y-3">
        <div><Label>Login ID</Label>
          <Input value={credForm.email} onChange={e => setCredForm({...credForm, email: e.target.value})} placeholder="Email or username" /></div>
        <div><Label>Password</Label>
          <Input type="text" value={credForm.password} onChange={e => setCredForm({...credForm, password: e.target.value})} placeholder="Set password" /></div>
        <Button onClick={onSet} className="w-full btn-primary">Set Credentials</Button>
      </div>
    </DialogContent>
  </Dialog>
);
