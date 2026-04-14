import { useState, useEffect, useMemo, useCallback } from 'react';
import axios from 'axios';
import { format, subDays, startOfDay } from 'date-fns';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  CheckCircle, XCircle,
  Clock, Smartphone, Calendar as CalendarIcon, Filter
} from 'lucide-react';
import SystemOverviewCards from '@/components/admin/SystemOverviewCards';
import TaskSummaryFilters from '@/components/admin/TaskSummaryFilters';
import { TaskSummaryTableInline } from '@/components/admin/TaskSummaryTable';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const AdminAnalytics = ({ stats, apiPrefix }) => {
  const base = apiPrefix ? `${BACKEND_URL}${apiPrefix}` : `${API}/admin`;
  const [yesterdaySummary, setYesterdaySummary] = useState(null);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [summaryError, setSummaryError] = useState(null);
  const [retailHeads, setRetailHeads] = useState([]);
  const [selectedRetailHead, setSelectedRetailHead] = useState('all');

  // Date mode: 'single' or 'range'
  const [dateMode, setDateMode] = useState('single');
  const [selectedDate, setSelectedDate] = useState(subDays(new Date(), 1));
  const [rangeFrom, setRangeFrom] = useState(subDays(new Date(), 7));
  const [rangeTo, setRangeTo] = useState(subDays(new Date(), 1));

  const fetchSummary = useCallback(async () => {
    try {
      setLoadingSummary(true);
      setSummaryError(null);
      let url = `${base}/yesterday-summary`;
      if (dateMode === 'range') {
        url += `?start_date=${format(rangeFrom, 'yyyy-MM-dd')}&end_date=${format(rangeTo, 'yyyy-MM-dd')}`;
      } else {
        url += `?date=${format(selectedDate, 'yyyy-MM-dd')}`;
      }
      const response = await axios.get(url);
      setYesterdaySummary(response.data);
    } catch (error) {
      setSummaryError(error.response?.data?.detail || error.message || 'Failed to load — server may be busy');
    } finally {
      setLoadingSummary(false);
    }
  }, [base, dateMode, selectedDate, rangeFrom, rangeTo]);

  const fetchRetailHeads = useCallback(async () => {
    try {
      const response = await axios.get(`${base}/users`);
      const heads = response.data.filter(user => user.role === 'head');
      setRetailHeads(heads);
    } catch (error) {
      devLog('Failed to load heads:', error.message);
    }
  }, [base]);

  useEffect(() => { fetchRetailHeads(); }, [fetchRetailHeads]);
  useEffect(() => { fetchSummary(); }, [fetchSummary]);

  // Filter stores by retail head
  const filteredStores = useMemo(() => {
    if (!yesterdaySummary?.stores) return [];
    if (selectedRetailHead === 'all') return yesterdaySummary.stores;
    return yesterdaySummary.stores.filter(
      s => s.retailHeadId === selectedRetailHead || s.retailHeadEmail === selectedRetailHead
    );
  }, [yesterdaySummary?.stores, selectedRetailHead]);

  // Recalculate stats for filtered stores
  const filteredStats = useMemo(() => {
    if (!yesterdaySummary?.tasks || filteredStores.length === 0) {
      return { completedTasks: 0, totalPossible: 0, completionRate: 0, mobileAuditCompleted: 0 };
    }
    const isRange = yesterdaySummary.dateRange;
    const totalTasks = yesterdaySummary.tasks.length;

    if (isRange) {
      const totalDays = yesterdaySummary.totalDays || 1;
      const completedTasks = filteredStores.reduce(
        (sum, store) => sum + store.tasks.reduce((s, t) => s + (t.greenDays || 0), 0), 0
      );
      const totalPossible = filteredStores.length * totalTasks * totalDays;
      const mobileAuditCompleted = filteredStores.reduce((s, st) => s + (st.mobileAudit?.greenDays || 0), 0);
      return {
        completedTasks,
        totalPossible,
        completionRate: totalPossible > 0 ? Math.round((completedTasks / totalPossible) * 100) : 0,
        mobileAuditCompleted,
      };
    }

    const completedTasks = filteredStores.reduce(
      (sum, store) => sum + store.tasks.filter(t => t.isGreen).length, 0
    );
    const totalPossible = filteredStores.length * totalTasks;
    const mobileAuditCompleted = filteredStores.filter(s => s.mobileAudit?.isGreen).length;
    return {
      completedTasks,
      totalPossible,
      completionRate: totalPossible > 0 ? Math.round((completedTasks / totalPossible) * 100) : 0,
      mobileAuditCompleted,
    };
  }, [filteredStores, yesterdaySummary]);

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    try {
      return new Date(dateStr + 'T00:00:00').toLocaleDateString('en-US', {
        weekday: 'short', year: 'numeric', month: 'short', day: 'numeric',
      });
    } catch (err) { return dateStr; }
  };

  if (!stats) return <div>Loading analytics...</div>;

  const isRange = yesterdaySummary?.dateRange;
  const today = startOfDay(new Date());

  return (
    <div className="space-y-8">
      {/* System overview cards */}
      <SystemOverviewCards stats={stats} />

      {/* Task Summary */}
      <Card data-testid="yesterday-summary-card">
        <CardHeader>
          <div className="flex flex-col gap-4">
            {/* Title row */}
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <CardTitle className="text-lg flex items-center gap-2">
                  <CalendarIcon className="w-5 h-5 text-primary" />
                  Task Summary Report
                </CardTitle>
                <CardDescription>
                  {isRange
                    ? `${formatDate(yesterdaySummary?.startDate)} - ${formatDate(yesterdaySummary?.endDate)} (${yesterdaySummary?.totalDays} days)`
                    : yesterdaySummary ? formatDate(yesterdaySummary.date) : 'Loading...'
                  }
                  {filteredStats && (
                    <span className="ml-3 text-green-600 font-medium">
                      {filteredStats.completionRate}% completion
                      {selectedRetailHead !== 'all' && ' (filtered)'}
                    </span>
                  )}
                </CardDescription>
              </div>

              {/* Stats */}
              {filteredStats && (
                <div className="flex gap-4 text-sm">
                  <div className="text-center">
                    <div className="text-2xl font-bold text-green-600">{filteredStats.completedTasks}</div>
                    <div className="text-xs text-muted-foreground">Tasks Completed</div>
                  </div>
                  <div className="text-center">
                    <div className="text-2xl font-bold text-blue-600">{filteredStats.mobileAuditCompleted}</div>
                    <div className="text-xs text-muted-foreground">Audits Verified</div>
                  </div>
                </div>
              )}
            </div>

            {/* Filters row */}
            <TaskSummaryFilters
              dateMode={dateMode} setDateMode={setDateMode}
              selectedDate={selectedDate} setSelectedDate={setSelectedDate}
              rangeFrom={rangeFrom} setRangeFrom={setRangeFrom}
              rangeTo={rangeTo} setRangeTo={setRangeTo}
              selectedRetailHead={selectedRetailHead} setSelectedRetailHead={setSelectedRetailHead}
              retailHeads={retailHeads}
              today={today}
              apiPrefix={apiPrefix}
            />
          </div>
        </CardHeader>
        <CardContent>
          <TaskSummaryTableInline
            yesterdaySummary={yesterdaySummary}
            filteredStores={filteredStores}
            isRange={isRange}
            loadingSummary={loadingSummary}
            summaryError={summaryError}
            dateMode={dateMode}
            onRetry={fetchSummary}
          />
        </CardContent>
      </Card>
    </div>
  );
};

export default AdminAnalytics;
