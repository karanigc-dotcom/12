/**
 * Optimistic mutation hooks for common write operations.
 *
 * These update the TanStack Query cache IMMEDIATELY on click,
 * then rollback if the API call fails. This makes the app feel
 * instant even on slow 3G connections.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Optimistic submission review (approve/reject).
 * Updates the submissions list in cache immediately.
 *
 * Usage:
 *   const review = useOptimisticReview(['head', 'submissions', period]);
 *   review.mutate({ submissionId, status: 'approved', rating: 5 });
 */
export function useOptimisticReview(queryKey) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ submissionId, status, rating, comments }) => {
      const { data } = await axios.post(`${API}/head/review`, { submissionId, status, rating, comments });
      return data;
    },
    onMutate: async ({ submissionId, status }) => {
      await qc.cancelQueries({ queryKey });
      const prev = qc.getQueryData(queryKey);
      qc.setQueryData(queryKey, (old) => {
        if (!Array.isArray(old)) return old;
        return old.map(s => s.id === submissionId ? { ...s, status } : s);
      });
      return { prev };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(queryKey, ctx.prev);
      toast.error('Review failed — reverted');
    },
    onSettled: () => qc.invalidateQueries({ queryKey }),
  });
}

/**
 * Optimistic attendance toggle (present/absent).
 * Updates the promoter attendance list in cache immediately.
 *
 * Usage:
 *   const toggle = useOptimisticAttendance(['manager', 'store-promoters']);
 *   toggle.mutate({ promoterId, present: true });
 */
export function useOptimisticAttendance(queryKey) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ promoterId, present, weekOff }) => {
      const { data } = await axios.post(`${API}/manager/mark-attendance`, { promoterId, present, weekOff });
      return data;
    },
    onMutate: async ({ promoterId, present, weekOff }) => {
      await qc.cancelQueries({ queryKey });
      const prev = qc.getQueryData(queryKey);
      qc.setQueryData(queryKey, (old) => {
        if (!old?.promoters) return old;
        return {
          ...old,
          promoters: old.promoters.map(p =>
            p.id === promoterId ? { ...p, present, weekOff: weekOff || false, justMarked: true } : p
          ),
        };
      });
      return { prev };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(queryKey, ctx.prev);
      toast.error('Attendance update failed — reverted');
    },
    onSettled: () => qc.invalidateQueries({ queryKey }),
  });
}

/**
 * Optimistic status toggle (activate/deactivate promoter).
 *
 * Usage:
 *   const toggle = useOptimisticPromoterStatus(queryKey);
 *   toggle.mutate({ promoterId, status: 'active' });
 */
export function useOptimisticPromoterStatus(queryKey) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ promoterId, status }) => {
      const { data } = await axios.put(`${API}/admin/promoters/${promoterId}`, { status });
      return data;
    },
    onMutate: async ({ promoterId, status }) => {
      await qc.cancelQueries({ queryKey });
      const prev = qc.getQueryData(queryKey);
      qc.setQueryData(queryKey, (old) => {
        if (!old) return old;
        const arr = Array.isArray(old) ? old : (old.promoters || []);
        const updated = arr.map(p => p.id === promoterId ? { ...p, status } : p);
        return Array.isArray(old) ? updated : { ...old, promoters: updated };
      });
      return { prev };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(queryKey, ctx.prev);
      toast.error('Status update failed — reverted');
    },
    onSettled: () => qc.invalidateQueries({ queryKey }),
  });
}
