import { useState, useEffect, useMemo } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Users, Store, ClipboardList, FileCheck, CheckCircle, XCircle, Clock, Smartphone, Calendar, Filter } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const AdminAnalytics = ({ stats }) => {
  const [yesterdaySummary, setYesterdaySummary] = useState(null);
  const [loadingSummary, setLoadingSummary] = useState(true);
  const [retailHeads, setRetailHeads] = useState([]);
  const [selectedRetailHead, setSelectedRetailHead] = useState('all');

  useEffect(() => {
    fetchYesterdaySummary();
    fetchRetailHeads();
  }, []);

  const fetchYesterdaySummary = async () => {
    try {
      setLoadingSummary(true);
      const response = await axios.get(`${API}/admin/yesterday-summary`);
      setYesterdaySummary(response.data);
    } catch (error) {
      console.error('Failed to fetch yesterday summary:', error);
    } finally {
      setLoadingSummary(false);
    }
  };

  const fetchRetailHeads = async () => {
    try {
      const response = await axios.get(`${API}/admin/users`);
      const heads = response.data.filter(user => user.role === 'head');
      setRetailHeads(heads);
    } catch (error) {
      console.error('Failed to fetch retail heads:', error);
    }
  };

  // Filter stores based on selected retail head
  const filteredStores = useMemo(() => {
    if (!yesterdaySummary?.stores) return [];
    if (selectedRetailHead === 'all') return yesterdaySummary.stores;
    
    return yesterdaySummary.stores.filter(store => {
      // Match by retail head ID or email
      return store.retailHeadId === selectedRetailHead || 
             store.retailHeadEmail === selectedRetailHead;
    });
  }, [yesterdaySummary?.stores, selectedRetailHead]);

  // Recalculate stats for filtered stores
  const filteredStats = useMemo(() => {
    if (!yesterdaySummary?.tasks || filteredStores.length === 0) {
      return { completedTasks: 0, totalPossible: 0, completionRate: 0, mobileAuditCompleted: 0 };
    }
    
    const totalTasks = yesterdaySummary.tasks.length;
    const completedTasks = filteredStores.reduce(
      (sum, store) => sum + store.tasks.filter(t => t.isGreen).length, 0
    );
    const totalPossible = filteredStores.length * totalTasks;
    const mobileAuditCompleted = filteredStores.filter(s => s.mobileAudit?.isGreen).length;
    
    return {
      completedTasks,
      totalPossible,
      completionRate: totalPossible > 0 ? Math.round((completedTasks / totalPossible) * 100) : 0,
      mobileAuditCompleted
    };
  }, [filteredStores, yesterdaySummary?.tasks]);

  const formatDate = (dateStr) => {
    if (!dateStr) return '';
    try {
      return new Date(dateStr + 'T00:00:00').toLocaleDateString('en-US', {
        weekday: 'short',
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      });
    } catch {
      return dateStr;
    }
  };

  if (!stats) {
    return <div>Loading analytics...</div>;
  }

  const cards = [
    {
      title: 'Total Users',
      value: stats.totalUsers,
      icon: Users,
      color: 'text-blue-600',
      testId: 'analytics-users',
    },
    {
      title: 'Total Stores',
      value: stats.totalStores,
      icon: Store,
      color: 'text-green-600',
      testId: 'analytics-stores',
    },
    {
      title: 'Task Templates',
      value: stats.totalTasks,
      icon: ClipboardList,
      color: 'text-yellow-600',
      testId: 'analytics-tasks',
    },
    {
      title: 'Total Submissions',
      value: stats.totalSubmissions,
      icon: FileCheck,
      color: 'text-purple-600',
      testId: 'analytics-submissions',
    },
  ];

  return (
    <div className="space-y-8">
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

      {/* Yesterday's Summary */}
      <Card data-testid="yesterday-summary-card">
        <CardHeader>
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <CardTitle className="text-lg flex items-center gap-2">
                <Calendar className="w-5 h-5 text-primary" />
                Yesterday's Task Summary
              </CardTitle>
              <CardDescription>
                {yesterdaySummary ? formatDate(yesterdaySummary.date) : 'Loading...'}
                {filteredStats && (
                  <span className="ml-3 text-green-600 font-medium">
                    {filteredStats.completionRate}% completion
                    {selectedRetailHead !== 'all' && ' (filtered)'}
                  </span>
                )}
              </CardDescription>
            </div>
            
            <div className="flex items-center gap-4">
              {/* Retail Head Filter Dropdown */}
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
          </div>
        </CardHeader>
        <CardContent>
          {loadingSummary ? (
            <div className="text-center py-8 text-muted-foreground">Loading yesterday's summary...</div>
          ) : !yesterdaySummary || yesterdaySummary.stores?.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <Calendar className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No data available for yesterday</p>
            </div>
          ) : filteredStores.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <Filter className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No stores found for the selected retail head</p>
              <p className="text-sm mt-2">Try selecting a different retail head or "All Retail Heads"</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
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
                          {task.isGreen ? (
                            <div className="flex justify-center" title={task.hasDeadline ? "Completed on time & approved" : "Approved"}>
                              <CheckCircle className="w-5 h-5 text-green-600" />
                            </div>
                          ) : task.submitted ? (
                            <div className="flex justify-center" title={`Status: ${task.status}${task.hasDeadline && !task.onTime ? ' (Late)' : ''}`}>
                              <XCircle className="w-5 h-5 text-red-400" />
                            </div>
                          ) : (
                            <div className="flex justify-center" title="Not submitted">
                              <span className="w-5 h-5 rounded-full border-2 border-gray-300"></span>
                            </div>
                          )}
                        </td>
                      ))}
                      <td className="text-center py-3 px-3 bg-blue-50/50">
                        {store.mobileAudit.isGreen ? (
                          <div className="flex justify-center" title="All 3 verified">
                            <CheckCircle className="w-5 h-5 text-green-600" />
                          </div>
                        ) : store.mobileAudit.hasAudit ? (
                          <div className="flex flex-col items-center" title={`${store.mobileAudit.verified}/3 verified`}>
                            <XCircle className="w-5 h-5 text-red-400" />
                            <span className="text-xs text-muted-foreground">{store.mobileAudit.verified}/3</span>
                          </div>
                        ) : (
                          <div className="flex justify-center" title="No audit task">
                            <span className="w-5 h-5 rounded-full border-2 border-gray-300"></span>
                          </div>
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
                <span>Completed & Approved</span>
              </div>
              <div className="flex items-center gap-2">
                <XCircle className="w-4 h-4 text-red-400" />
                <span>Submitted but not approved/on-time</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-4 h-4 rounded-full border-2 border-gray-300 inline-block"></span>
                <span>Not submitted</span>
              </div>
              <div className="flex items-center gap-2">
                <Clock className="w-3 h-3 text-yellow-600" />
                <span>Time-bound task (must be on-time)</span>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default AdminAnalytics;
