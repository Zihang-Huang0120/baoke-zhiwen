from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag_core import KnowledgeBase, classify_question, fallback_answer, local_structured_answer  # noqa: E402


class RagCoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = KnowledgeBase(ROOT / "data" / "knowledge_index.json")

    def test_search_health_insurance(self) -> None:
        hits = self.kb.search("健康保险为什么风险难预测？", top_k=5)
        self.assertTrue(hits, "expected at least one health insurance hit")
        combined = "\n".join(hit.chunk.text + " " + " ".join(hit.chunk.tags) for hit in hits)
        self.assertTrue("健康保险" in combined or "风险评估" in combined)

    def test_search_kmeans_case(self) -> None:
        hits = self.kb.search("如何解释K-Means信用卡客户分群案例？", top_k=5)
        self.assertTrue(hits, "expected at least one K-Means hit")
        combined = "\n".join(hit.chunk.text + " " + " ".join(hit.chunk.tags) for hit in hits)
        self.assertTrue("K-Means" in combined or "客户分群" in combined)

    def test_search_machine_learning(self) -> None:
        hits = self.kb.search("机器学习过拟合和泛化能力是什么意思？", top_k=8)
        self.assertTrue(hits, "expected at least one machine learning hit")
        combined = "\n".join(hit.chunk.source + " " + hit.chunk.text + " " + " ".join(hit.chunk.tags) for hit in hits)
        self.assertTrue("机器学习" in combined or "深度学习" in combined or "模型评估" in combined)

    def test_search_risk_management(self) -> None:
        hits = self.kb.search("信用风险管理和金融风险管理有什么关系？", top_k=8)
        self.assertTrue(hits, "expected at least one risk management hit")
        combined = "\n".join(hit.chunk.source + " " + hit.chunk.text + " " + " ".join(hit.chunk.tags) for hit in hits)
        self.assertTrue("信用风险" in combined or "金融风险" in combined or "风险管理" in combined)

    def test_fallback_answer_contains_ai_label(self) -> None:
        hits = self.kb.search("保险欺诈与道德风险有什么区别？", top_k=3)
        answer = fallback_answer("保险欺诈与道德风险有什么区别？", hits)
        self.assertIn("AI生成", answer)
        self.assertIn("本地知识库检索模式", answer)

    def test_open_scope_adds_general_extension(self) -> None:
        hits = self.kb.search("如何利用机器学习与深度学习做风险识别？", top_k=5)
        answer = local_structured_answer("如何利用机器学习与深度学习做风险识别？", hits, scope="explore")
        self.assertIn("开放拓展", answer)
        self.assertIn("通用学科知识", answer)

    def test_data_lab_mode_outputs_code_skeleton(self) -> None:
        question = "请教学生一步步完成K-Means客户分群数据分析，并给出Python代码骨架。"
        self.assertEqual(classify_question(question), "lab")
        hits = self.kb.search(question, top_k=5)
        answer = local_structured_answer(question, hits, intent="lab")
        self.assertIn("手动操作流程", answer)
        self.assertIn("Python代码骨架", answer)
        self.assertIn("pd.read_csv", answer)

    def test_review_mode_outputs_rubric(self) -> None:
        question = "请按评分量表批改一段保险科技数据分析实验报告，并给出修改建议。"
        self.assertEqual(classify_question(question), "review")
        hits = self.kb.search(question, top_k=5)
        answer = local_structured_answer(question, hits, intent="review")
        self.assertIn("批改量表", answer)
        self.assertIn("教师复核", answer)


if __name__ == "__main__":
    unittest.main()
