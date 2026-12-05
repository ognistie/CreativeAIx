"""Executa planos declarativos offline e retoma checkpoints sem repetir efeitos incertos."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
import threading
from time import monotonic
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.headless import compile_goal, execute, prepare
from core.lab_budget import Budget, RequestLimit, budget_scope
from core.budget_journal import BudgetDenied
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, TaskLedger, _valid_task_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path, nargs='?', help='JSON com goal, session e plan/subtasks/steps')
    parser.add_argument('--goal', help='Pedido em linguagem natural; usa Maestro e agentes existentes')
    parser.add_argument('--interactive', action='store_true', help='Recebe pedidos offline em sequência na mesma sessão')
    parser.add_argument('--session', default='cli', help='Identidade da conversa')
    parser.add_argument('--allow-models', action='store_true', help='Autoriza inferência sob orçamento explícito')
    parser.add_argument('--budget-usd', type=float, default=0.0)
    parser.add_argument('--model-calls', type=int, default=30)
    parser.add_argument('--tokens', type=int, default=100000)
    parser.add_argument('--reconcile-observed', help='Observa efeito nativo interrompido sem repetir a ação')
    parser.add_argument('--operator', help='Identificação do operador da reconciliação supervisionada')
    parser.add_argument('--adaptive', action='store_true', help='Replaneja falha pré-efeito sob autorização e orçamento de modelos')
    parser.add_argument('--ledger', type=Path, required=True, help='Pasta explícita de checkpoints')
    parser.add_argument('--resume', help='Identificador retornado na primeira execução')
    parser.add_argument('--check', action='store_true', help='Somente validar; não inicializa executor')
    parser.add_argument('--actions', type=int, default=100)
    parser.add_argument('--seconds', type=int, default=300)
    args = parser.parse_args(argv)
    if args.interactive:
        if any((args.request, args.goal is not None, args.resume, args.reconcile_observed,
                args.check, args.allow_models, args.adaptive)):
            parser.error('--interactive aceita somente pedidos offline digitados no terminal.')
        options = ['--ledger', str(args.ledger), '--session', args.session,
                   '--actions', str(args.actions), '--seconds', str(args.seconds), '--tokens', str(args.tokens)]
        try:
            while True:
                goal = input('Creative AIx> ' if sys.stdin.isatty() else '').strip()
                if goal == '/sair':
                    return 0
                if goal.startswith('/retomar '):
                    main([*options, '--resume', goal.removeprefix('/retomar ').strip()])
                elif goal:
                    main([*options, '--goal', goal])
        except EOFError:
            return 0
        except KeyboardInterrupt:
            return 130
    token = args.resume or 'cli-' + uuid4().hex
    try:
        if args.reconcile_observed:
            if args.goal or args.request or args.resume or args.allow_models or not args.operator:
                raise ValueError('Reconciliação exige somente task_id, ledger, session e operator.')
            from core.conventional_resume import reconcile_observations
            report = reconcile_observations(TaskLedger(args.ledger), args.reconcile_observed,
                                            session=args.session, operator=args.operator)
            print(json.dumps(report, ensure_ascii=True))
            return 0 if report['reconciled_nodes'] else 1
        from math import isfinite
        if (not _valid_task_id(token) or not 1 <= args.seconds <= 86400 or not 1 <= args.actions <= 1000
                or not isfinite(args.budget_usd) or args.budget_usd < 0
                or not 1 <= args.model_calls <= 1000 or not 1 <= args.tokens <= 10000000
                or sum(value is not None for value in (args.request, args.goal, args.resume)) != 1):
            raise ValueError('Pedido ou prazo fora dos limites.')
        ledger = TaskLedger(args.ledger)
        deadline = monotonic() + args.seconds
        cancelled = threading.Event().is_set
        budget = None
        saved = args.ledger / 'requests' / (token + '.json')
        if args.request is not None:
            if args.request.stat().st_size > 262144:
                raise ValueError('Pedido excede o limite.')
            request = json.loads(args.request.read_text(encoding='utf-8-sig'))
        elif args.resume:
            if saved.stat().st_size > 262144:
                raise ValueError('Pedido persistido excede o limite.')
            request = json.loads(saved.read_text(encoding='utf-8'))
            if not isinstance(request, dict) or request.get('session') != args.session:
                raise ValueError('Esta tarefa pertence a outra sessão.')
        elif args.goal:
            if args.check:
                raise ValueError('--check exige plano declarativo; não chama modelos para validar.')
            budget = Budget(args.budget_usd if args.allow_models else 0.0, args.seconds,
                            args.model_calls if args.allow_models else 0, args.tokens, cancelled)
            planning = RunContext(args.goal, cancelled, deadline, budget=budget, max_actions=args.actions)
            planning.task_id = token
            planning.bind_budget_journal(ledger.root, persist_deadline=True)
            print(json.dumps({'task_id': token, 'state': 'planning'}), flush=True)
            with redirect_stdout(sys.stderr):
                from core.cli_context import conversation_context, resolve_goal
                goal = resolve_goal(args.goal, ledger, args.session)
                conversation = conversation_context(ledger, args.session) if args.allow_models else ''
                request = compile_goal(goal, args.session, budget=budget, allow_models=args.allow_models,
                                       conversation=conversation)
        else:
            raise ValueError('Informe request, --goal ou --resume.')
        if budget is None:
            budget = Budget(args.budget_usd if args.allow_models else 0.0, args.seconds,
                            args.model_calls if args.allow_models else 0, args.tokens, cancelled)
        prepare(request)
        if args.check:
            print(json.dumps({'valid': True, 'executed': False}))
            return 0
        if not args.resume:
            saved.parent.mkdir(parents=True, exist_ok=True)
            with saved.open('x', encoding='utf-8') as stream:
                import os
                json.dump(request, stream, ensure_ascii=True)
                stream.flush()
                os.fsync(stream.fileno())
        print(json.dumps({'task_id': token, 'state': 'admitted'}), flush=True)
        patcher = None
        if args.adaptive:
            if not args.allow_models or args.budget_usd <= 0:
                raise ValueError('Replanejamento por modelo exige autorização e orçamento explícitos.')
            if budget is None:
                budget = Budget(args.budget_usd, args.seconds, args.model_calls, args.tokens, cancelled)
            from core.headless import model_patch
            patcher = lambda state: model_patch(request['goal'], state, budget=budget, session=request['session'])
        with budget_scope(budget), redirect_stdout(sys.stderr):
            result = execute(request, ledger, token, resume=bool(args.resume),
                             max_actions=args.actions, deadline=deadline, cancelled=cancelled, budget=budget, patcher=patcher)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (ValueError, OSError, LedgerUnavailable, RequestLimit, BudgetDenied) as error:
        print(json.dumps({'task_id': token, 'status': 'blocked', 'error': str(error)}, ensure_ascii=True), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(json.dumps({'task_id': token, 'status': 'interrupted', 'automatic_replay': False}), file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
