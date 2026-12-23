"""Prop order and quote-only Prop simulation. No peer or pair state."""
from .leg import LegController
from . import paper
from ..contracts import require


class PropController(LegController):
    role = 'prop'
    protected_mode = 'paper'

    def __init__(self, lane, order, key, mode):
        super().__init__(lane,order,key,mode)
        self._quotes = lane if mode == 'paper' else None

    def paper_entry(self):
        require(self.mode=='paper','PAPER_MODE','Quote-only mode required.')
        initial = paper.mark(self._quotes,self.order)
        require(-float(self.order.sl)<initial['pnl']<float(self.order.tp),'PAPER_QUOTE','Spread exceeds bracket.')
        return initial['entry']

    def paper_status(self, entry, previous, closing):
        require(self.mode=='paper','PAPER_MODE','Quote-only mode required.')
        return paper.observe(self._quotes,self.order,entry,previous,closing)
