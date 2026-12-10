from datetime import date, timedelta
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from .models import Book, BorrowRequest, MyUser, profile


class LibraryModelsAndAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = MyUser.objects.create_user(
            email="student@example.com",
            name="Student User",
            password="password123",
        )
        self.librarian = MyUser.objects.create_user(
            email="librarian@example.com",
            name="Librarian User",
            password="password123",
        )
        self.librarian.is_librarian = True
        self.librarian.save()

        self.book = Book.objects.create(
            title="Test Book",
            author="Test Author",
            is_available=True,
        )

    def test_is_staff_property_returns_boolean(self):
        self.assertFalse(self.user.is_staff)
        self.assertTrue(self.librarian.is_staff)

    def test_register_and_login_api(self):
        reg_res = self.client.post(
            reverse("registre"),
            {
                "email": "newuser@example.com",
                "name": "New User",
                "password": "secret123",
                "password2": "secret123",
            },
            format="json",
        )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)

        bad_login = self.client.post(
            reverse("Login"),
            {"email": "newuser@example.com", "password": "wrong"},
            format="json",
        )
        self.assertEqual(bad_login.status_code, status.HTTP_404_NOT_FOUND)

        good_login = self.client.post(
            reverse("Login"),
            {"email": "newuser@example.com", "password": "secret123"},
            format="json",
        )
        self.assertEqual(good_login.status_code, status.HTTP_200_OK)
        self.assertIn("Token", good_login.data)

    def test_borrow_request_create_approve_and_return_flow(self):
        # Student creates borrow request
        self.client.force_authenticate(user=self.user)
        today = date.today()
        req_res = self.client.post(
            reverse("request"),
            {
                "book": self.book.id,
                "start_date": str(today),
                "end_date": str(today + timedelta(days=5)),
            },
            format="json",
        )
        self.assertEqual(req_res.status_code, status.HTTP_201_CREATED)
        req_id = req_res.data["request_id"]

        # Librarian approves borrow request
        self.client.force_authenticate(user=self.librarian)
        approve_res = self.client.patch(
            reverse("approvale", kwargs={"pk": req_id}),
            {"status": BorrowRequest.APPROVED},
            format="json",
        )
        self.assertEqual(approve_res.status_code, status.HTTP_200_OK)
        self.book.refresh_from_db()
        self.assertFalse(self.book.is_available)

        # Librarian marks as returned
        return_res = self.client.patch(
            reverse("approvale", kwargs={"pk": req_id}),
            {"status": BorrowRequest.RETURNED},
            format="json",
        )
        self.assertEqual(return_res.status_code, status.HTTP_200_OK)
        self.book.refresh_from_db()
        self.assertTrue(self.book.is_available)

    def test_librarian_cannot_create_borrow_request(self):
        self.client.force_authenticate(user=self.librarian)
        today = date.today()
        req_res = self.client.post(
            reverse("request"),
            {
                "book": self.book.id,
                "start_date": str(today),
                "end_date": str(today + timedelta(days=2)),
            },
            format="json",
        )
        self.assertEqual(req_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_csv_download_missing_user_returns_404(self):
        self.client.force_authenticate(user=self.librarian)
        res = self.client.get(reverse("api_download", kwargs={"user_email": "missing@example.com"}))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_web_pages_render_for_anonymous_and_authenticated(self):
        login_res = self.client.get(reverse("login"))
        self.assertEqual(login_res.status_code, 200)
        reg_res = self.client.get(reverse("register"))
        self.assertEqual(reg_res.status_code, 200)
        dash_redirect = self.client.get(reverse("user_dashboard"))
        self.assertEqual(dash_redirect.status_code, 302)

    def test_overdue_fine_and_upi_payment_flow(self):
        today = date.today()
        overdue_req = BorrowRequest.objects.create(
            user=self.user,
            book=self.book,
            start_date=today - timedelta(days=10),
            end_date=today - timedelta(days=3),
            status=BorrowRequest.APPROVED,
        )
        self.assertEqual(overdue_req.overdue_days, 3)
        self.assertEqual(overdue_req.fine_amount, 30)

        # Student submits UPI UTR reference
        self.client.force_authenticate(user=self.user)
        pay_res = self.client.post(
            reverse("api_fine_pay", kwargs={"pk": overdue_req.id}),
            {"upi_transaction_id": "432198765432"},
            format="json",
        )
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)
        overdue_req.refresh_from_db()
        self.assertEqual(overdue_req.upi_transaction_id, "432198765432")
        self.assertFalse(overdue_req.fine_paid)

        # Librarian verifies & marks fine paid
        self.client.force_authenticate(user=self.librarian)
        verify_res = self.client.patch(
            reverse("api_fine_pay", kwargs={"pk": overdue_req.id}),
            {},
            format="json",
        )
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
        overdue_req.refresh_from_db()
        self.assertTrue(overdue_req.fine_paid)
