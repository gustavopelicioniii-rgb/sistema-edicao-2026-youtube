import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from motor import estilos_video as ev, producao_guiada as gui
from motor.util import ErroFluxo, gravar_json, ler_json

class Estilos(unittest.TestCase):
    def test_original_sem_ajustes(self):
        original={"formato":"vertical"}
        self.assertIs(ev.resolver(original,{},{}),original)

    def test_episodio_pode_trocar_estilo_do_canal(self):
        canal={"estilo_video":{"id":"montagem-propria","motor":"algoritmo"}}
        self.assertTrue(ev.resolver({},canal,{})["estilo_video"]["somente_proprio"])
        ajuste={"estilo_video":ev.opcoes({"estilo":"documentario-vox","formato":"ambos","legenda":"desligada"})}
        p=ev.resolver({},canal,ajuste)
        self.assertFalse(p["estilo_video"]["somente_proprio"])
        self.assertFalse(p["legendas"]["ativas"])
        self.assertEqual(p["formato"],"horizontal")
        self.assertEqual(canal["estilo_video"]["id"],"montagem-propria")

    def test_predefinicao_nao_autoriza_chamadas(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(gui,"PERFIS",Path(tmp)):
            p=Path(tmp)/"meu.json"
            gravar_json(p,{"idioma":"pt"})
            gui.salvar_estilo("meu",{"estilo":"documentario-vox","autorizar_ia":True})
            self.assertNotIn("autorizar_ia",ler_json(p)["estilo_video"])
            self.assertEqual(ler_json(p)["idioma"],"pt")

    def test_rejeita_opcoes_invalidas(self):
        for d in ({"teto_chamadas":-1},{"teto_chamadas":True},{"motor":"invalido"},{"autorizar_ia":"sim"}):
            with self.assertRaises(ErroFluxo): ev.opcoes(d)

    def test_docx(self):
        f=io.BytesIO()
        with zipfile.ZipFile(f,"w") as z:
            z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Olá</w:t></w:r></w:p><w:p><w:r><w:t>Porto</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(gui.texto_docx(f.getvalue()),"Olá\n\nPorto")
        with self.assertRaises(ErroFluxo): gui.texto_docx(b"erro")
