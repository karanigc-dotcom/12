import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Flame, Clock, Target, Phone, Filter, RotateCcw } from 'lucide-react';

export const HeadLeadSummaryCards = ({ summary }) => (
  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
    <Card className="bg-blue-50 border-none">
      <CardContent className="p-3 flex items-center gap-2">
        <Target className="w-4 h-4 text-blue-600" />
        <div>
          <div className="text-xl font-bold text-blue-600">{summary.totalLeads || 0}</div>
          <div className="text-[9px] uppercase text-muted-foreground">Total</div>
        </div>
      </CardContent>
    </Card>
    <Card className="bg-indigo-50 border-none">
      <CardContent className="p-3 flex items-center gap-2">
        <Phone className="w-4 h-4 text-indigo-600" />
        <div>
          <div className="text-xl font-bold text-indigo-600">{summary.contacted || 0}</div>
          <div className="text-[9px] uppercase text-muted-foreground">Contacted ({summary.contactedRate || 0}%)</div>
        </div>
      </CardContent>
    </Card>
    <Card className="bg-red-50 border-none">
      <CardContent className="p-3 flex items-center gap-2">
        <Flame className="w-4 h-4 text-red-600" />
        <div>
          <div className="text-xl font-bold text-red-600">{summary.hotLeads || 0}</div>
          <div className="text-[9px] uppercase text-muted-foreground">Hot Leads</div>
        </div>
      </CardContent>
    </Card>
    <Card className="bg-yellow-50 border-none">
      <CardContent className="p-3 flex items-center gap-2">
        <Clock className="w-4 h-4 text-yellow-600" />
        <div>
          <div className="text-xl font-bold text-yellow-600">{summary.overdueFollowups || 0}</div>
          <div className="text-[9px] uppercase text-muted-foreground">Overdue</div>
        </div>
      </CardContent>
    </Card>
    <Card className="bg-green-50 border-none">
      <CardContent className="p-3 flex items-center gap-2">
        <Target className="w-4 h-4 text-green-600" />
        <div>
          <div className="text-xl font-bold text-green-600">{summary.closedWon || 0}</div>
          <div className="text-[9px] uppercase text-muted-foreground">Won ({summary.conversionRate || 0}%)</div>
        </div>
      </CardContent>
    </Card>
  </div>
);

export const HeadLeadFilters = ({ options, filterStore, setFilterStore, filterPromoter, setFilterPromoter, dateFrom, setDateFrom, dateTo, setDateTo, hasFilters, clearFilters }) => (
  <Card className="border-dashed" data-testid="head-leads-filters">
    <CardContent className="p-3">
      <div className="flex items-center gap-2 mb-2">
        <Filter className="w-4 h-4 text-muted-foreground" />
        <span className="text-xs font-semibold uppercase text-muted-foreground">Filters</span>
        {hasFilters && (
          <Button variant="ghost" size="sm" onClick={clearFilters} className="ml-auto h-7 text-xs" data-testid="head-filter-clear">
            <RotateCcw className="w-3 h-3 mr-1" />Clear
          </Button>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <Select value={filterStore} onValueChange={setFilterStore}>
          <SelectTrigger className="text-xs h-9" data-testid="head-filter-store">
            <SelectValue placeholder="Store" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Stores</SelectItem>
            {(options.stores || []).map((s) => (
              <SelectItem key={s.storeId} value={s.storeId}>{s.name || s.storeId}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filterPromoter} onValueChange={setFilterPromoter}>
          <SelectTrigger className="text-xs h-9" data-testid="head-filter-promoter">
            <SelectValue placeholder="Promoter" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Promoters</SelectItem>
            {(options.promoters || []).map((p) => (
              <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="text-xs h-9" data-testid="head-filter-date-from" />
        <Input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="text-xs h-9" data-testid="head-filter-date-to" />
      </div>
    </CardContent>
  </Card>
);
