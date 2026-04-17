import { useState, useCallback } from 'react';
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel,
  AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle,
} from '@/components/ui/alert-dialog';

/**
 * Hook that replaces window.confirm() with a Shadcn AlertDialog.
 *
 * Usage:
 *   const { confirm, ConfirmDialog } = useConfirm();
 *   const handleDelete = async (id) => {
 *     const ok = await confirm('Delete this user?', 'This action cannot be undone.');
 *     if (!ok) return;
 *     await axios.delete(...);
 *   };
 *   return <>{...}<ConfirmDialog /></>;
 */
export function useConfirm() {
  const [state, setState] = useState({ open: false, title: '', description: '', resolve: null });

  const confirm = useCallback((title = 'Are you sure?', description = '') => {
    return new Promise((resolve) => {
      setState({ open: true, title, description, resolve });
    });
  }, []);

  const handleAction = (result) => {
    state.resolve?.(result);
    setState({ open: false, title: '', description: '', resolve: null });
  };

  const ConfirmDialog = () => (
    <AlertDialog open={state.open} onOpenChange={(o) => { if (!o) handleAction(false); }}>
      <AlertDialogContent data-testid="confirm-dialog">
        <AlertDialogHeader>
          <AlertDialogTitle>{state.title}</AlertDialogTitle>
          {state.description && <AlertDialogDescription>{state.description}</AlertDialogDescription>}
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={() => handleAction(false)} data-testid="confirm-cancel">Cancel</AlertDialogCancel>
          <AlertDialogAction onClick={() => handleAction(true)} className="bg-red-600 hover:bg-red-700" data-testid="confirm-action">
            Delete
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );

  return { confirm, ConfirmDialog };
}
