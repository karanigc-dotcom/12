import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Building2, Target, ChevronDown, ChevronUp, Phone, Eye } from 'lucide-react';

export const HeadBreakdownTable = ({ headBreakdown }) => {
  if (!headBreakdown?.length) return null;
  return (
    <Card data-testid="power-head-breakdown">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Building2 className="w-4 h-4" />Retail Head Breakdown
        </CardTitle>
      </CardHeader>
      <CardContent className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="border-b bg-muted/40">
              <th className="text-left py-2 px-3 font-medium">Head</th>
              <th className="text-center py-2 px-3 font-medium">Total Leads</th>
              <th className="text-center py-2 px-3 font-medium">Contacted</th>
              <th className="text-center py-2 px-3 font-medium">Ctd %</th>
              <th className="text-center py-2 px-3 font-medium">Won</th>
              <th className="text-center py-2 px-3 font-medium">Lost</th>
              <th className="text-center py-2 px-3 font-medium">Hot</th>
              <th className="text-center py-2 px-3 font-medium">Won %</th>
            </tr></thead>
            <tbody className="divide-y">
              {headBreakdown.map(h => (
                <tr key={h.retailHeadId} className="hover:bg-muted/30">
                  <td className="py-2 px-3"><div className="font-medium">{h.retailHeadEmail}</div><div className="text-muted-foreground">{h.storeCount} stores</div></td>
                  <td className="py-2 px-3 text-center">{h.totalLeads}</td>
                  <td className="py-2 px-3 text-center text-indigo-600 font-medium">{h.contacted || 0}</td>
                  <td className="py-2 px-3 text-center text-indigo-600">{h.contactedRate || 0}%</td>
                  <td className="py-2 px-3 text-center text-green-600 font-semibold">{h.closedWon}</td>
                  <td className="py-2 px-3 text-center text-red-500">{h.closedLost}</td>
                  <td className="py-2 px-3 text-center">{h.hotPending > 0 && <Badge className="bg-red-500 text-white text-[9px] px-1.5">{h.hotPending}</Badge>}</td>
                  <td className="py-2 px-3 text-center">
                    <div className="flex items-center justify-center gap-2">
                      <div className="w-12 bg-gray-200 rounded-full h-2"><div className="bg-blue-500 h-2 rounded-full" style={{ width: `${Math.min(h.conversionRate, 100)}%` }} /></div>
                      <span className="text-xs">{h.conversionRate}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
};

export const StoreLeadRow = ({ lead, onSelect }) => (
  <div className="flex items-center justify-between bg-white p-2 rounded border text-xs">
    <div className="flex-1 min-w-0">
      <span className="font-medium">{lead.customerName}</span>
      <span className="ml-2 text-muted-foreground">{lead.productInterested}</span>
      <div className="flex items-center gap-2 mt-0.5">
        <Badge variant="outline" className="text-[9px]">{lead.status}</Badge>
        <Badge className={`text-[9px] px-1 py-0 ${lead.priority === 'Hot' ? 'bg-red-500 text-white' : 'bg-gray-200'}`}>
          {lead.aiScore?.temperature || lead.priority}
        </Badge>
        {lead.assignedPromoterName && (
          <Badge variant="outline" className="text-[9px] bg-purple-50 text-purple-700 border-purple-200">{lead.assignedPromoterName}</Badge>
        )}
      </div>
    </div>
    <div className="flex gap-1">
      <a href={`tel:${lead.mobileNumber}`}><Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-green-600"><Phone className="w-3.5 h-3.5" /></Button></a>
      <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={() => onSelect(lead)}><Eye className="w-3.5 h-3.5" /></Button>
    </div>
  </div>
);

export const StorePerformanceRow = ({ store, isExpanded, onToggle, storeLeads, onSelectLead }) => (
  <div>
    <div className="flex items-center justify-between p-3 cursor-pointer hover:bg-muted/30"
      onClick={onToggle} data-testid={`power-store-${store.storeId}`}>
      <div className="flex-1 min-w-0">
        <div className="font-medium text-sm">{store.storeName}</div>
        <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
          <span className="text-muted-foreground/70">{store.retailHeadEmail}</span>
          <span>{store.totalLeads} leads</span>
          <span className="text-indigo-600">{store.contacted || 0} contacted ({store.contactedRate || 0}%)</span>
          <span className="text-green-600">{store.closedWon} won</span>
          <span className="font-medium">{store.conversionRate}%</span>
          {store.hotPending > 0 && <Badge className="bg-red-500 text-white text-[9px] px-1 py-0">{store.hotPending} hot</Badge>}
          {store.escalations > 0 && <Badge className="bg-orange-500 text-white text-[9px] px-1 py-0">{store.escalations} esc</Badge>}
        </div>
      </div>
      {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
    </div>
    {isExpanded && (
      <div className="bg-muted/20 border-t p-2 space-y-1.5">
        {storeLeads.length === 0
          ? <p className="text-xs text-muted-foreground text-center py-3">No leads</p>
          : storeLeads.map(lead => <StoreLeadRow key={lead.id} lead={lead} onSelect={onSelectLead} />)
        }
      </div>
    )}
  </div>
);
