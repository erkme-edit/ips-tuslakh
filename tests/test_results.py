"""/results: файл байхгүй бол тоо зохиохгүй (null), байвал run_eval-тэй ижил тоо."""
from fastapi.testclient import TestClient

import config
import results
import server

client = TestClient(server.app)


def test_missing_files_give_null(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "EVAL", tmp_path)              # хоосон eval хавтас
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)           # ml_results.json ч алга
    d = client.get("/results").json()
    assert d == {"ml": None, "llm": None, "rag": None}


def test_llm_and_rag_metrics_from_files(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "EVAL", tmp_path)
    (tmp_path / "results.csv").write_text(
        "ID,олонлог,зөв_профайл,зөв_зөрчил,baseline_профайл,baseline_зөрчил,llm_профайл,llm_зөрчил,llm_төлөв,llm_алдаа\n"
        "P01,хөгжүүлэлт,Хамгаалалттай,True,Хамгаалалттай,False,Хамгаалалттай,True,үнэлэгдсэн,\n"
        "P02,хөгжүүлэлт,Өсөлтийн,False,Тэнцвэртэй,False,Өсөлтийн,False,кэш,\n"
        "P21,шалгалт,Тэнцвэртэй,False,Тэнцвэртэй,False,,False,үнэлэгдээгүй,429\n", encoding="utf-8-sig")
    (tmp_path / "rag_results.csv").write_text(
        "асуулт,эх_сурвалж_файл,хайлт_зөв,иш_зөв,сөрөг_зөв,төлөв\n"
        "a,x.pdf,True,True,,хариулсан\nb,y.pdf,True,False,,кэш\nc,ОЛДОХГҮЙ,,,True,хариулсан\nd,z.pdf,,,,хариулаагүй\n",
        encoding="utf-8-sig")
    d = client.get("/results").json()
    llm = d["llm"]
    assert llm["llm_үнэлэгдсэн"] == 2 and llm["llm_үнэлэгдээгүй"] == 1
    all_ = llm["хэсгүүд"][0]
    assert all_["llm"]["n"] == 2 and all_["llm"]["accuracy"] == 1.0   # үнэлэгдээгүйг тооцоогүй
    assert all_["baseline"]["n"] == 3 and round(all_["baseline"]["accuracy"], 3) == 0.667
    assert llm["хэсгүүд"][2]["llm"] is None                           # P21 үнэлэгдээгүй
    rag = d["rag"]
    assert rag["хариулсан"] == 3 and rag["хариулаагүй"] == 1
    assert rag["хайлт_зөв"] == {"зөв": 2, "нийт": 2, "хувь": 1.0}
    assert rag["иш_зөв"] == {"зөв": 1, "нийт": 2, "хувь": 0.5}
    assert rag["сөрөг_зөв"] == {"зөв": 1, "нийт": 1, "хувь": 1.0}
