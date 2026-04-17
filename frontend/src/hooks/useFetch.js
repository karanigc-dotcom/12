/**
 * Drop-in replacement for the useEffect+useState+fetchX pattern.
 *
 * Before:
 *   const [data, setData] = useState([]);
 *   const fetchData = async () => { const r = await axios.get(url); setData(r.data); };
 *   useEffect(() => { fetchData(); }, [deps]);
 *
 * After:
 *   const { data = [], refetch } = useFetch(['key'], '/admin/stores');
 */
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export function useFetch(key, path, { enabled = true, staleTime = 30_000, ...opts } = {}) {
  return useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data } = await axios.get(`${API}${path}`);
      return data;
    },
    enabled,
    staleTime,
    ...opts,
  });
}

/**
 * useFetch with dynamic query params.
 * Params with null/undefined/'all'/'' values are excluded.
 *
 * Usage:
 *   const { data } = useFetchParams(['promoters', page, search], '/admin/promoters', { page, search, category });
 */
export function useFetchParams(key, path, params, opts = {}) {
  const filtered = Object.fromEntries(
    Object.entries(params || {}).filter(([, v]) => v != null && v !== '' && v !== 'all')
  );
  const qs = new URLSearchParams(filtered).toString();
  const fullPath = qs ? `${path}?${qs}` : path;
  return useFetch(key, fullPath, opts);
}
