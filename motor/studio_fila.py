"""Histórico local da fila do painel, com retomada segura após reiniciar."""
from __future__ import annotations

import json
import sqlite3
from collections import deque
from contextlib import closing
from datetime import datetime
from pathlib import Path


class HistoricoFila:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conectar()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS fila (id TEXT PRIMARY KEY, dados TEXT NOT NULL)")

    def _conectar(self):
        return sqlite3.connect(self.arquivo, timeout=5)

    def carregar(self) -> list[dict]:
        with closing(self._conectar()) as db:
            linhas = db.execute("SELECT dados FROM fila ORDER BY rowid").fetchall()
        trabalhos = []
        for (dados,) in linhas:
            t = json.loads(dados)
            t["linhas"] = deque(t.get("linhas", []), maxlen=5000)
            if t["status"] == "rodando":
                t["status"] = "interrompido"
                t["fim"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                t["linhas"].append("Execução interrompida. Revise o último resultado e retome a etapa.")
                t["n"] += 1
                self.salvar(t)
            trabalhos.append(t)
        return trabalhos

    def salvar(self, trabalho: dict) -> None:
        registro = {**trabalho, "linhas": list(trabalho["linhas"])}
        dados = json.dumps(registro, ensure_ascii=False)
        with closing(self._conectar()) as db, db:
            db.execute("INSERT INTO fila(id,dados) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET dados=excluded.dados",
                       (trabalho["id"], dados))
