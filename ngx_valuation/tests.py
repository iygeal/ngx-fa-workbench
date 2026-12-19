from unittest.mock import patch
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from .models import IntrinsicAnalysis
from .services import ValuationService


class AsynchronousCommentaryTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.sample_analysis = IntrinsicAnalysis.objects.create(
            ticker="DANGCEM",
            sector="NON_BANK",
            operating_profit=Decimal("1000000.00"),
            finance_income=Decimal("50000.00"),
            one_off_gains=Decimal("0.00"),
            tax_expenses=Decimal("200000.00"),
            profit_after_tax=Decimal("800000.00"),
            finance_cost=Decimal("100000.00"),
            total_equity=Decimal("5000000.00"),
            total_debt=Decimal("1000000.00"),
            net_operating_cash_flow=Decimal("1200000.00"),
            capex_ppe=Decimal("300000.00"),
            total_os=Decimal("17040507405.00"),
            current_sp=Decimal("650.00"),
            total_div=Decimal("340000.00"),
            fifty_two_week_high=Decimal("700.00"),
            fifty_two_week_low=Decimal("300.00"),
            sma_50=Decimal("620.00"),
            sma_200=Decimal("550.00"),
            report_quarter="FY",
            current_inf=Decimal("22.50"),
            ai_commentary=""
        )

    def test_quick_scan_view_redirects_immediately_without_calling_gemini(self):
        post_data = {
            'ticker': 'MTNN',
            'sector': 'NON_BANK',
            'operating_profit': '500000',
            'finance_income': '10000',
            'one_off_gains': '0',
            'tax_expenses': '100000',
            'profit_after_tax': '400000',
            'finance_cost': '50000',
            'total_equity': '2000000',
            'total_debt': '500000',
            'net_operating_cash_flow': '600000',
            'capex_ppe': '150000',
            'total_os': '20000000000',
            'current_sp': '250',
            'total_div': '150000',
            'fifty_two_week_high': '300',
            'fifty_two_week_low': '180',
            'sma_50': '240',
            'sma_200': '220',
            'report_quarter': 'FY',
            'current_inf': '20.00',
        }
        with patch.object(ValuationService, 'get_ai_memo') as mock_memo:
            response = self.client.post(reverse('quick_scan'), post_data)
            self.assertEqual(response.status_code, 302)
            mock_memo.assert_not_called()
            mtnn = IntrinsicAnalysis.objects.get(ticker='MTNN')
            self.assertEqual(mtnn.ai_commentary, "")
            self.assertRedirects(response, reverse('analysis_results', kwargs={'pk': mtnn.pk}))

    def test_generate_commentary_requires_post(self):
        url = reverse('generate_commentary', kwargs={'pk': self.sample_analysis.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 405)
    def test_generate_commentary_returns_cached_if_already_populated(self):
        self.sample_analysis.ai_commentary = "### Existing Investment Memo\n\n* Key point 1"
        self.sample_analysis.save(update_fields=['ai_commentary'])

        url = reverse('generate_commentary', kwargs={'pk': self.sample_analysis.pk})
        with patch.object(ValuationService, 'get_ai_memo') as mock_memo:
            response = self.client.post(url)
            self.assertEqual(response.status_code, 200)
            mock_memo.assert_not_called()
            self.assertIn("Existing Investment Memo", response.content.decode())

    def test_generate_commentary_calls_generator_and_persists_to_db(self):
        generated_memo = "### AI Investment Memo\n\n* **Valuation Verdict**: Undervalued."
        url = reverse('generate_commentary', kwargs={'pk': self.sample_analysis.pk})

        with patch.object(ValuationService, 'get_ai_memo', return_value=generated_memo) as mock_memo:
            response = self.client.post(url)
            self.assertEqual(response.status_code, 200)
            mock_memo.assert_called_once()
            self.sample_analysis.refresh_from_db()
            self.assertEqual(self.sample_analysis.ai_commentary, generated_memo)
            self.assertIn("AI Investment Memo", response.content.decode())

    def test_generate_commentary_handles_service_error_gracefully(self):
        error_msg = "Error generating AI memo: 429 Quota Exceeded"
        url = reverse('generate_commentary', kwargs={'pk': self.sample_analysis.pk})

        with patch.object(ValuationService, 'get_ai_memo', return_value=error_msg):
            response = self.client.post(url)
            self.assertEqual(response.status_code, 200)
            content = response.content.decode()
            self.assertIn("AI Commentary Unavailable", content)
            self.assertIn("Retry Commentary Generation", content)
            self.sample_analysis.refresh_from_db()
            self.assertEqual(self.sample_analysis.ai_commentary, "")

    def test_results_page_shows_skeleton_when_empty_and_content_when_present(self):
        url = reverse('analysis_results', kwargs={'pk': self.sample_analysis.pk})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("commentary-skeleton", response.content.decode())
        self.assertIn("loadCommentary", response.content.decode())

        self.sample_analysis.ai_commentary = "### Pre-generated Memo\n\n* **Buy**"
        self.sample_analysis.save(update_fields=['ai_commentary'])

        response2 = self.client.get(url)
        self.assertEqual(response2.status_code, 200)
        self.assertNotIn("commentary-skeleton", response2.content.decode())
        self.assertIn("Pre-generated Memo", response2.content.decode())

