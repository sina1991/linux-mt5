"""One-account execution port. No peer observations or authority to select an exit."""
from ..contracts import require


class LegController:
    role = None
    protected_mode = None

    def __init__(self, lane, order, key, mode):
        require(mode in ('broker','local',self.protected_mode) and order.request_id == key+':'+self.role,
                'LEG_BINDING','Invalid account mode or request ID.')
        self.order, self.key, self.mode = order, key, mode
        self._lane = lane if mode in ('broker','local') else None

    def _submit(self, operation, *args):
        require(self.mode in ('broker','local'), 'LEG_PROTECTED', 'Protected leg cannot access an execution lane.')
        return self._lane.call(operation, self.order, *args)

    def entry(self, preview, fault='none', *, owner_run=None):
        require(owner_run is None or (preview and self.mode=='broker'),
                'PROFILE_BINDING_CHANGED','Ownership hint is preview-only.')
        args = (self.key, preview, fault)
        return self._submit('entry', *args, *((owner_run,) if owner_run else ()))

    def observe(self):
        return self._submit('observe')

    def exit(self, evidence):
        require(evidence.get('ticket') and not evidence.get('closed')
                and evidence.get('status') in ('filled','partial'),
                'LEG_EVIDENCE','Confirmed managed position required.')
        return self._submit('exit', evidence['ticket'], self.order.request_id+':exit')
