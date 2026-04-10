import { useState, useEffect, useMemo, useCallback } from 'react';
import axios from 'axios';
import { format, subDays, startOfDay } from 'date-fns';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import {
  Users, Store, ClipboardList, FileCheck, CheckCircle, XCircle,
  Clock, Smartphone, Calendar as CalendarIcon, Filter, CalendarRange
} from 'lucide-react';
import { cn } from '@/lib/utils';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';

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
      console.error('Failed to fetch summary:', error);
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
      console.error('Failed to fetch retail heads:', error);
    }
  }, []);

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
    } catch { return dateStr; }
  };

  if (!stats) return <div>Loading analytics...</div>;

  const cards = [
    { title: 'Total Users', value: stats.totalUsers, icon: Users, color: 'text-blue-600', testId: 'analytics-users' },
    { title: 'Total Stores', value: stats.totalStores, icon: Store, color: 'text-green-600', testId: 'analytics-stores' },
    { title: 'Task Templates', value: stats.totalTasks, icon: ClipboardList, color: 'text-yellow-600', testId: 'analytics-tasks' },
    { title: 'Total Submissions', value: stats.totalSubmissions, icon: FileCheck, color: 'text-purple-600', testId: 'analytics-submissions' },
  ];

  const isRange = yesterdaySummary?.dateRange;
  const today = startOfDay(new Date());

  return (
    <div className="space-y-8">
      {/* System overview cards */}
      <div>
        <h2 className="text-2xl font-semibold mb-6">System Overview</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {cards.map((card) => {
            const Icon = card.icon;
            return (
              <Card key={card.title} className="card-hover" data-testid={card.testId}>
                <CardHeader className="pb-3">
                  <CardDescription className="text-xs uppercase tracking-wider flex items-center">
                    <Icon className={`w-4 h-4 mr-2 ${card.color}`} />
                    {card.title}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className={`text-4xl font-bold ${card.color}`}>{card.value}</div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>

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
            <div className="flex flex-wrap items-center gap-3">
              {/* Date mode toggle */}
              <div className="flex border rounded-md overflow-hidden" data-testid="date-mode-toggle">
                <button
                  className={cn(
                    'px-3 py-1.5 text-xs font-medium transition-colors',
                    dateMode === 'single'
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-muted text-muted-foreground hover:bg-muted/80'
                  )}
                  onClick={() => setDateMode('single')}
                  data-testid="date-mode-single"
                >
                  <CalendarIcon className="w-3 h-3 inline mr-1" /> Single Date
                </button>
                <button
                  className={cn(
                    'px-3 py-1.5 text-xs font-medium transition-colors',
                    dateMode === 'range'
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-muted text-muted-foreground hover:bg-muted/80'
                  )}
                  onClick={() => setDateMode('range')}
                  data-testid="date-mode-range"
                >
                  <CalendarRange className="w-3 h-3 inline mr-1" /> Date Range
                </button>
              </div>

              {/* Date Pickers */}
              {dateMode === 'single' ? (
                <Popover>
                  <PopoverTrigger asChild>
                    <Button
                      variant="outline"
                      size="sm"
                      className="w-[200px] justify-start text-left font-normal"
                      data-testid="date-picker-single"
                    >
                      <CalendarIcon className="mr-2 h-4 w-4" />
                      {format(selectedDate, 'MMM dd, yyyy')}
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent className="w-auto p-0" align="start">
                    <Calendar
                      mode="single"
                      selected={selectedDate}
                      onSelect={(d) => d && setSelectedDate(d)}
                      disabled={(d) => d > today}
                      initialFocus
                    />
                  </PopoverContent>
                </Popover>
              ) : (
                <div className="flex items-center gap-2">
                  <Popover>
                    <PopoverTrigger asChild>
                      <Button
                        variant="outline"
                        size="sm"
                        className="w-[160px] justify-start text-left font-normal"
                        data-testid="date-picker-range-from"
                      >
                        <CalendarIcon className="mr-2 h-4 w-4" />
                        {format(rangeFrom, 'MMM dd, yyyy')}
                      </Button>
                    </PopoverTrigger>
                    <PopoverContent className="w-auto p-0" align="start">
                      <Calendar
                        mode="single"
                        selected={rangeFrom}
                        onSelect={(d) => d && setRangeFrom(d)}
                        disabled={(d) => d > rangeTo || d > today}
                        initialFocus
                      />
                    </PopoverContent>
                  </Popover>
                  <span className="text-muted-foreground text-sm">to</span>
                  <Popover>
                    <PopoverTrigger asChild>
                      <Button
                        variant="outline"
                        size="sm"
                        className="w-[160px] justify-start text-left font-normal"
                        data-testid="date-picker-range-to"
                      >
                        <CalendarIcon className="mr-2 h-4 w-4" />
                        {format(rangeTo, 'MMM dd, yyyy')}
                      </Button>
                    </PopoverTrigger>
                    <PopoverContent className="w-auto p-0" align="start">
                      <Calendar
                        mode="single"
                        selected={rangeTo}
                        onSelect={(d) => d && setRangeTo(d)}
                        disabled={(d) => d < rangeFrom || d > today}
                        initialFocus
                      />
                    </PopoverContent>
                  </Popover>
                </div>
              )}

              {/* Divider */}
              <div className="h-6 w-px bg-border hidden md:block" />

              {/* Retail Head Filter */}
              <div className="flex items-center gap-2">
                <Filter className="w-4 h-4 text-muted-foreground" />
                <Select value={selectedRetailHead} onValueChange={setSelectedRetailHead}>
                  <SelectTrigger className="w-[200px]" data-testid="retail-head-filter">
                    <SelectValue placeholder="Filter by Retail Head" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Retail Heads</SelectItem>
                    {retailHeads.map((head) => (
                      <SelectItem key={head.id} value={head.id}>
                        {head.name || head.email}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {/* PDF Export */}
              <PdfDownloadButton
                endpoint={`${apiPrefix || '/admin'}/export-task-summary-pdf?date=${dateMode === 'single' ? format(selectedDate, 'yyyy-MM-dd') : format(rangeFrom, 'yyyy-MM-dd')}`}
                filename={`ValuePlus_TaskSummary_${format(selectedDate, 'yyyy-MM-dd')}.pdf`}
                label="Download PDF"
                testId="task-summary-pdf-btn"
              />
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {loadingSummary ? (
            <div className="text-center py-8 text-muted-foreground">Loading summary...</div>
          ) : summaryError ? (
            <div className="text-center py-8 space-y-3">
              <p className="text-red-600 font-medium">Failed to load summary</p>
              <p className="text-sm text-muted-foreground">{summaryError}</p>
              <button onClick={fetchSummary} className="text-sm text-primary underline">Retry</button>
            </div>
          ) : !yesterdaySummary || yesterdaySummary.stores?.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <CalendarIcon className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No data available for the selected {dateMode === 'range' ? 'date range' : 'date'}</p>
            </div>
          ) : filteredStores.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <Filter className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No stores found for the selected retail head</p>
              <p className="text-sm mt-2">Try selecting a different retail head or "All Retail Heads"</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="summary-table">
                <thead>
                  <tr className="border-b bg-muted/50">
                    <th className="text-left py-3 px-4 font-semibold sticky left-0 bg-muted/50 z-10">Store</th>
                    {yesterdaySummary.tasks?.map((task) => (
                      <th key={task.id} className="text-center py-3 px-3 font-semibold min-w-[100px]">
                        <div className="flex flex-col items-center gap-1">
                          <span className="text-xs leading-tight">{task.title}</span>
                          {task.hasDeadline && (
                            <Clock className="w-3 h-3 text-yellow-600" title="Time-bound task" />
                          )}
                        </div>
                      </th>
                    ))}
                    <th className="text-center py-3 px-3 font-semibold min-w-[100px] bg-blue-50">
                      <div className="flex flex-col items-center gap-1">
                        <span className="text-xs leading-tight">Mobile Audit</span>
                        <Smartphone className="w-3 h-3 text-blue-600" />
                      </div>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStores.map((store) => (
                    <tr key={store.storeId} className="border-b hover:bg-muted/30">
                      <td className="py-3 px-4 sticky left-0 bg-white z-10">
                        <div className="font-medium">{store.storeName}</div>
                        <div className="text-xs text-muted-foreground">{store.storeId}</div>
                      </td>
                      {store.tasks?.map((task) => (
                        <td key={task.taskId} className="text-center py-3 px-3">
                          {isRange ? (
                            <RangeCellTask task={task} />
                          ) : (
                            <SingleCellTask task={task} />
                          )}
                        </td>
                      ))}
                      <td className="text-center py-3 px-3 bg-blue-50/50">
                        {isRange ? (
                          <RangeCellAudit audit={store.mobileAudit} />
                        ) : (
                          <SingleCellAudit audit={store.mobileAudit} />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Legend */}
          {yesterdaySummary?.stores?.length > 0 && (
            <div className="mt-4 pt-4 border-t flex flex-wrap gap-6 text-xs text-muted-foreground">
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-600" />
                <span>{isRange ? 'All days completed & approved' : 'Completed & Approved'}</span>
              </div>
              <div className="flex items-center gap-2">
                <XCircle className="w-4 h-4 text-red-400" />
                <span>{isRange ? 'Partially completed / not approved' : 'Submitted but not approved/on-time'}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full border-2 border-gray-300 inline-block"></span>
                <span>Not submitted</span>
              </div>
              <div className="flex items-center gap-2">
                <Clock className="w-3 h-3 text-yellow-600" />
                <span>Time-bound task (must be on-time)</span>
              </div>
              {isRange && (
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono bg-muted px-1 rounded">X/Y</span>
                  <span>Green days out of total days</span>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

/* ─── Cell renderers ─── */

const SingleCellTask = ({ task }) => {
  if (task.isGreen) {
    return (
      <div className="flex justify-center" title={task.hasDeadline ? 'Completed on time & approved' : 'Approved'}>
        <CheckCircle className="w-5 h-5 text-green-600" />
      </div>
    );
  }
  if (task.submitted) {
    return (
      <div className="flex justify-center" title={`Status: ${task.status}${task.hasDeadline && !task.onTime ? ' (Late)' : ''}`}>
        <XCircle className="w-5 h-5 text-red-400" />
      </div>
    );
  }
  return (
    <div className="flex justify-center" title="Not submitted">
      <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
    </div>
  );
};

const SingleCellAudit = ({ audit }) => {
  if (audit.isGreen) {
    return (
      <div className="flex justify-center" title="All 3 verified">
        <CheckCircle className="w-5 h-5 text-green-600" />
      </div>
    );
  }
  if (audit.hasAudit) {
    return (
      <div className="flex flex-col items-center" title={`${audit.verified}/3 verified`}>
        <XCircle className="w-5 h-5 text-red-400" />
        <span className="text-xs text-muted-foreground">{audit.verified}/3</span>
      </div>
    );
  }
  return (
    <div className="flex justify-center" title="No audit task">
      <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
    </div>
  );
};

const RangeCellTask = ({ task }) => {
  const { greenDays, totalDays, submittedDays } = task;
  const allGreen = greenDays === totalDays && totalDays > 0;
  const noneSubmitted = submittedDays === 0;

  if (allGreen) {
    return (
      <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days approved`}>
        <CheckCircle className="w-5 h-5 text-green-600" />
        <span className="text-xs text-green-600 font-medium">{greenDays}/{totalDays}</span>
      </div>
    );
  }
  if (noneSubmitted) {
    return (
      <div className="flex justify-center" title="Not submitted any day">
        <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days approved, ${submittedDays} submitted`}>
      <XCircle className="w-5 h-5 text-red-400" />
      <span className="text-xs text-muted-foreground font-medium">{greenDays}/{totalDays}</span>
    </div>
  );
};

const RangeCellAudit = ({ audit }) => {
  const { greenDays, totalDays, auditDays } = audit;
  const allGreen = greenDays === totalDays && totalDays > 0;

  if (allGreen) {
    return (
      <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days all verified`}>
        <CheckCircle className="w-5 h-5 text-green-600" />
        <span className="text-xs text-green-600 font-medium">{greenDays}/{totalDays}</span>
      </div>
    );
  }
  if (!auditDays || auditDays === 0) {
    return (
      <div className="flex justify-center" title="No audit tasks">
        <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days fully verified`}>
      <XCircle className="w-5 h-5 text-red-400" />
      <span className="text-xs text-muted-foreground font-medium">{greenDays}/{totalDays}</span>
    </div>
  );
};

export default AdminAnalytics;
