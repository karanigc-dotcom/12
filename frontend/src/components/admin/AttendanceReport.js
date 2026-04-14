import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { format, subDays, startOfDay } from 'date-fns';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import {
  MapPin, Calendar as CalendarIcon, CheckCircle, XCircle, Filter, RefreshCw
} from 'lucide-react';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

const AttendanceReport = ({ apiPrefix = '/api/admin' }) => {
  const base = `${BACKEND_URL}${apiPrefix}`;
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState(new Date());
  const [retailHeadFilter, setRetailHeadFilter] = useState('all');

  const fetchReport = useCallback(async () => {
    try {
      setLoading(true);
      const dateStr = format(selectedDate, 'yyyy-MM-dd');
      const res = await axios.get(`${base}/location-report?date=${dateStr}`);
      setReport(res.data);
    } catch (err) {
      devLog('Failed to load attendance report:', err.message);
    } finally {
      setLoading(false);
    }
  }, [base, selectedDate]);

  useEffect(() => { fetchReport(); }, [fetchReport]);

  const filteredManagers = report?.managers?.filter(m => {
    if (retailHeadFilter === 'all') return true;
    return m.retailHeadId === retailHeadFilter;
  }) || [];

  // Extract unique retail heads from managers
  const retailHeads = [];
  const seenHeads = new Set();
  (report?.managers || []).forEach(m => {
    if (m.retailHeadId && !seenHeads.has(m.retailHeadId)) {
      seenHeads.add(m.retailHeadId);
      retailHeads.push({ id: m.retailHeadId, name: m.retailHeadName || m.retailHeadId });
    }
  });

  const today = startOfDay(new Date());

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Attendance Tracking</h2>
          <p className="text-sm text-muted-foreground">
            Hourly location check (10:30 AM - 9:30 PM IST) &bull; {report?.radius || 700}m radius
          </p>
        </div>
        <Button variant="outline" onClick={fetchReport}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline" size="sm" className="w-[200px] justify-start" data-testid="attendance-date-picker">
              <CalendarIcon className="mr-2 h-4 w-4" />
              {format(selectedDate, 'MMM dd, yyyy')}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={selectedDate} onSelect={(d) => d && setSelectedDate(d)}
              disabled={(d) => d > today} initialFocus />
          </PopoverContent>
        </Popover>

        {retailHeads.length > 0 && (
          <div className="flex items-center gap-2">
            <Filter className="w-4 h-4 text-muted-foreground" />
            <Select value={retailHeadFilter} onValueChange={setRetailHeadFilter}>
              <SelectTrigger className="w-[200px]" data-testid="attendance-head-filter">
                <SelectValue placeholder="Filter by Retail Head" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Retail Heads</SelectItem>
                {retailHeads.map(h => <SelectItem key={h.id} value={h.id}>{h.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        )}
      </div>

      {/* Stats */}
      {report?.stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card>
            <CardContent className="pt-4">
              <p className="text-xs text-muted-foreground">Total Managers</p>
              <p className="text-2xl font-bold">{report.stats.totalManagers}</p>
            </CardContent>
          </Card>
          <Card className="border-green-200 bg-green-50/50">
            <CardContent className="pt-4">
              <p className="text-xs text-green-600">Present Pings</p>
              <p className="text-2xl font-bold text-green-600">{report.stats.totalPresent}</p>
            </CardContent>
          </Card>
          <Card className="border-red-200 bg-red-50/50">
            <CardContent className="pt-4">
              <p className="text-xs text-red-600">Absent Pings</p>
              <p className="text-2xl font-bold text-red-600">{report.stats.totalAbsent}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <p className="text-xs text-muted-foreground">No Data</p>
              <p className="text-2xl font-bold text-gray-400">{report.stats.totalNoData}</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Grid */}
      <Card data-testid="attendance-grid">
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <MapPin className="w-5 h-5 text-primary" />
            Location Report — {format(selectedDate, 'EEE, MMM d, yyyy')}
          </CardTitle>
          <CardDescription>
            Green = Present (within {report?.radius || 700}m), Red = Outside radius, Grey = No data received
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-muted-foreground">Loading report...</div>
          ) : filteredManagers.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <MapPin className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No manager data for this date</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="attendance-table">
                <thead>
                  <tr className="border-b bg-muted/50">
                    <th className="text-left py-3 px-4 font-semibold sticky left-0 bg-muted/50 z-10 min-w-[160px]">
                      Manager / Store
                    </th>
                    {report?.trackingSlots?.map(slot => (
                      <th key={slot} className="text-center py-3 px-2 font-semibold min-w-[60px]">
                        <span className="text-xs">{slot}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredManagers.map(mgr => (
                    <tr key={mgr.managerId} className="border-b hover:bg-muted/30">
                      <td className="py-3 px-4 sticky left-0 bg-white z-10">
                        <div className="font-medium text-xs">{mgr.managerEmail}</div>
                        <div className="text-xs text-muted-foreground">{mgr.storeName || mgr.storeId}</div>
                      </td>
                      {report.trackingSlots.map(slot => {
                        const sd = mgr.slots[slot];
                        if (!sd || sd.status === 'no_data') {
                          return (
                            <td key={slot} className="text-center py-3 px-2">
                              <div className="flex justify-center" title="No data">
                                <span className="w-6 h-6 rounded-full bg-gray-200 inline-block" />
                              </div>
                            </td>
                          );
                        }
                        if (sd.status === 'present') {
                          return (
                            <td key={slot} className="text-center py-3 px-2">
                              <div className="flex justify-center" title={`Present - ${sd.distance}m`}>
                                <CheckCircle className="w-6 h-6 text-green-600" />
                              </div>
                            </td>
                          );
                        }
                        return (
                          <td key={slot} className="text-center py-3 px-2">
                            <div className="flex flex-col items-center" title={`Absent - ${sd.distance}m away`}>
                              <XCircle className="w-6 h-6 text-red-500" />
                              <span className="text-[10px] text-red-400">{sd.distance}m</span>
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Legend */}
          {filteredManagers.length > 0 && (
            <div className="mt-4 pt-4 border-t flex flex-wrap gap-6 text-xs text-muted-foreground">
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-600" />
                <span>Present (within {report?.radius || 700}m)</span>
              </div>
              <div className="flex items-center gap-2">
                <XCircle className="w-4 h-4 text-red-500" />
                <span>Absent (outside radius)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full bg-gray-200 inline-block" />
                <span>No data (app not open / no ping)</span>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default AttendanceReport;
