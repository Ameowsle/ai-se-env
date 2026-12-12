# Implements: REQ-1, REQ-2, REQ-21, CLS-AppServer
"""Wires configuration, database, repositories, services and the HTTP server."""

from http.server import HTTPServer

from app.api_router import ApiRouter
from app.config import Config
from app.database import Database
from app.expense_repository import ExpenseRepository
from app.member_repository import MemberRepository
from app.money import Money
from app.request_handler import RequestHandler
from app.services import BalanceService, ExpenseService, SettlementService
from app.settlement_calculator import SettlementCalculator
from app.settlement_repository import SettlementRepository
from app.static_files import StaticFiles


class AppServer:
    def __init__(self, config=None):
        self.config = config if config is not None else Config.load()
        self.db = Database(self.config.db_path)

        members = MemberRepository(self.db)
        expenses = ExpenseRepository(self.db)
        settlements = SettlementRepository(self.db)
        money = Money()
        calculator = SettlementCalculator()

        balance_service = BalanceService(members, expenses, settlements, calculator)
        expense_service = ExpenseService(expenses, members, money)
        settlement_service = SettlementService(settlements, members, money)

        self.router = ApiRouter(
            members,
            expense_service,
            settlement_service,
            balance_service,
        )
        self.static_files = StaticFiles()
        self._members = members

    def run(self):
        self.db.connect()
        self.db.initialize()
        self._members.seed_members()
        server = self.build_server()
        print(f"Flat-share expenses on http://{self.config.host}:{self.config.port}")
        print(f"Database: {self.config.db_path}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            self.db.close()

    def build_server(self):
        RequestHandler.router = self.router
        RequestHandler.static_files = self.static_files
        return HTTPServer((self.config.host, self.config.port), RequestHandler)
