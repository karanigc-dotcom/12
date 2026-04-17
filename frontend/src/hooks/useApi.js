/**
 * Centralized API hooks powered by TanStack Query.
 *
 * Usage:
 *   const { data, isLoading } = useApiQuery(['admin','analytics'], '/api/admin/analytics');
 *   const mutation = useApiMutation('/api/admin/stores', { onSuccess: () => ... });
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * Generic GET query hook.
 * @param {string[]} key   - TanStack cache key, e.g. ['admin','stores']
 * @param {string}   path  - API path WITHOUT /api prefix, e.g. '/admin/stores'
 * @param {object}   opts  - Extra useQuery options (enabled, staleTime, etc.)
 */
export function useApiQuery(key, path, opts = {}) {
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data } = await axios.get(`${API}${path}`);
      return data;
    },
    ...opts,
  });
}

/**
 * Generic GET query with query params.
 */
export function useApiQueryWithParams(key, path, params, opts = {}) {
  const qs = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v != null && v !== '' && v !== 'all')
  ).toString();
  const fullPath = qs ? `${path}?${qs}` : path;
  return useQuery({
    queryKey: [...key, params],
    queryFn: async () => {
      const { data } = await axios.get(`${API}${fullPath}`);
      return data;
    },
    ...opts,
  });
}

/**
 * Generic mutation hook (POST/PUT/DELETE).
 * @param {string} path    - API path
 * @param {object} opts    - Extra useMutation options
 * @param {string} method  - 'post' | 'put' | 'delete'
 */
export function useApiMutation(path, opts = {}, method = 'post') {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body) => {
      const { data } = await axios[method](`${API}${path}`, body);
      return data;
    },
    onSuccess: (...args) => {
      opts.onSuccess?.(...args);
    },
    onError: (err) => {
      opts.onError?.(err);
    },
    ...opts,
  });
}

/**
 * Invalidate cache keys after mutations.
 */
export function useInvalidate() {
  const qc = useQueryClient();
  return (...keys) => keys.forEach((k) => qc.invalidateQueries({ queryKey: k }));
}
