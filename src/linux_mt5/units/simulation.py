"""Offline closed-pair scenario orchestration. Never opens a trading Store or Bridge."""
from ..contracts import require
from .simulation_policy import initial, advance
from .simulation_store import database, create_run, read_run, save_run
from .simulation_report import report, export_csv


def dispatch(home, simulation_id, action, scenario=None):
    if action=='create':
        state = initial(scenario)
        state.update(simulation_id=simulation_id, broker_verified=False, execution=False)
        return create_run(home,simulation_id,scenario,state)
    if action in ('status','history','report','export-json','export-csv'):
        with database(home,simulation_id) as db:
            _, state = read_run(db)
        if action=='history':
            return dict(simulation_id=simulation_id,history=state['history'])
        if action in ('report','export-json'):
            return report(state)
        if action=='export-csv':
            return dict(simulation_id=simulation_id,csv=export_csv(state))
        return state
    require(action in ('run','step','pause','resume','stop'),'SIMULATION_INPUT','Unknown simulation action.')
    while True:
        with database(home,simulation_id,write=True) as db:
            scenario,state = read_run(db)
            terminal = state['status'] in ('failed','ended','exhausted','completed','stopped','scenario_exhausted','review')
            if action=='stop':
                # Explicit offline cancellation; keep all events/results already committed.
                if not terminal:
                    state.update(status='stopped',stop_reason='OPERATOR_STOP',paused=False)
            elif action in ('pause','resume'):
                require(not terminal,'SIMULATION_TRANSITION','Simulation is terminal.')
                state['paused'] = action=='pause'
            elif not terminal and not state['paused']:
                if state['cursor'] < len(scenario['events']):
                    state = advance(state,scenario['events'][state['cursor']])
                if state['cursor']==len(scenario['events']) and state['status'] not in (
                        'failed','ended','exhausted','completed','stopped','awaiting_approval','review'):
                    state.update(status='scenario_exhausted',stop_reason='NO_MORE_EVENTS')
            save_run(db,state)
        if action!='run' or state['paused'] or terminal or state['cursor']>=len(scenario['events']):
            return state
