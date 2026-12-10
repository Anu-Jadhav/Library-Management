# API code
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from .serializers import *
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.permissions import IsAuthenticated
from .models import *
import csv
from django.http import HttpResponse

def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }

class RegisterApiView(APIView):
    def post(self,request,format=None):
        serializer=MyUserserializrs(data=request.data)
        if serializer.is_valid(raise_exception=True):
            user=serializer.save()
            return Response({"msg":"registetion successfull"},status=status.HTTP_201_CREATED)
        return Response(serializer.errors,status=status.HTTP_400_BAD_REQUEST)
from django.db.models import Count

class LoginApiView(APIView):
    def post(self, request, format=None):
        serializer = MyUserLoginserializrs(data=request.data)
        if serializer.is_valid(raise_exception=True):
            email = serializer.validated_data.get("email")
            password = serializer.validated_data.get("password")
            user = authenticate(email=email, password=password)
            if user is not None:
                if user.is_librarian:
                    books = Book.objects.all()
                else:
                    books = Book.objects.filter(is_available=True)
                serialized_books = allbookShow(books, many=True)
                token = get_tokens_for_user(user)
                return Response({"Token": token, "book_list": serialized_books.data}, status=status.HTTP_200_OK)
            else:
                return Response(
                    {'errors': {'non_field_errors': ['Email and password not found.']}},
                    status=status.HTTP_404_NOT_FOUND
                )

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


class BooksAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        user = request.user
        if user.is_librarian:
            books = Book.objects.all()
        else:
            books = Book.objects.filter(is_available=True)
        serializer = allbookShow(books, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
       
class BookCreateAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request):
        if not request.user.is_librarian:
            return Response({"error": "You are not authorized to add books."} ,status=status.HTTP_403_FORBIDDEN)
        serializer=BookSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ProfileApiView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, format=None):
        serializer = ProfileSerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class PasschangeApi(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request, format=None):
        serializer = ChangePasswordSerializers(data=request.data, context={'user': request.user})
        if serializer.is_valid(raise_exception=True):
            return Response({"msg": "Password change successful"}, status=status.HTTP_200_OK)
        return Response({'errors': {'non_field_errors': ['Password not found']}}, status=status.HTTP_404_NOT_FOUND)

class BorrowRequestCreateAPIView(APIView):
    permission_classes=[IsAuthenticated]
    def post(self, request):
        user = request.user
        if user.is_librarian:
            return Response({"error": "Librarians cannot create borrow requests."}, status=status.HTTP_403_FORBIDDEN)

        serializer = BorrowRequestSerializer(data=request.data, context={'request': request})
        
        if serializer.is_valid():
            borrow_request = serializer.save(user=user)
            return Response({
                "message": "Borrow request created successfully.",
                "request_id": borrow_request.id
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        

class BorrowRequestApprovalAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, pk):
        if not request.user.is_librarian:
            return Response({"error": "You are not authorized to approve or deny borrow requests."},status=status.HTTP_403_FORBIDDEN,)
        try:
            borrow_request = BorrowRequest.objects.get(id=pk)
        except BorrowRequest.DoesNotExist:
            return Response({"error": f"Borrow request with ID {pk} not found."},status=status.HTTP_404_NOT_FOUND,)

        if borrow_request.status not in [BorrowRequest.PENDING, BorrowRequest.APPROVED]:
            return Response({"error": "Only pending or approved requests can be updated."},status=status.HTTP_400_BAD_REQUEST)

        serializer = BorrowRequestStatusUpdateSerializer(borrow_request, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({"message": "Borrow request updated successfully.", "data": serializer.data}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


from rest_framework.pagination import PageNumberPagination

class BorrowHistoryAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):   
        if request.user.is_librarian:
            borrow_requests = BorrowRequest.objects.all()
        else:
            borrow_requests = BorrowRequest.objects.filter(user=request.user)

        serializer = BorrowHistorySerializer(borrow_requests, many=True)
        return Response(serializer.data ,status=status.HTTP_200_OK )
    

class DownloadBorrowHistoryCSV(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_email=None):
        if request.user.is_librarian:
            if user_email:
                try:
                    user = MyUser.objects.get(email=user_email)
                except MyUser.DoesNotExist:
                    return Response({"error": f"User with email {user_email} not found."}, status=status.HTTP_404_NOT_FOUND)
                borrow_requests = BorrowRequest.objects.filter(user=user)
                filename = f"borrow_history_{user.email}.csv"
            else:
                borrow_requests = BorrowRequest.objects.all()
                filename = "borrow_history_all.csv"
        else:
            user = request.user
            borrow_requests = BorrowRequest.objects.filter(user=user)
            filename = f"borrow_history_{user.email}.csv"

        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        writer = csv.writer(response)
        writer.writerow([
            'User Name', 'Book Title', 'Book Author', 'Start Date', 'End Date',
            'Returned Date', 'Status', 'Overdue Days', 'Fine (INR)', 'Fine Paid', 'UPI Reference'
        ])

        if not borrow_requests.exists():
            writer.writerow(['No Data', '-', '-', '-', '-', '-', '-', '0', '0', '-', '-'])
            return response

        for borrow_request in borrow_requests:
            writer.writerow([
                borrow_request.user.name,
                borrow_request.book.title,
                borrow_request.book.author,
                borrow_request.start_date,
                borrow_request.end_date,
                borrow_request.returned_date or '-',
                borrow_request.status,
                borrow_request.overdue_days,
                borrow_request.fine_amount,
                'Yes' if borrow_request.fine_paid else 'No',
                borrow_request.upi_transaction_id or '-',
            ])

        return response


from django.conf import settings as django_settings
from django.utils import timezone
from urllib.parse import quote
import base64
import io
import qrcode


class FinePaymentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            borrow_request = BorrowRequest.objects.get(id=pk)
        except BorrowRequest.DoesNotExist:
            return Response({"error": "Borrow request not found."}, status=status.HTTP_404_NOT_FOUND)

        if not request.user.is_librarian and borrow_request.user != request.user:
            return Response({"error": "You are not authorized to pay this fine."}, status=status.HTTP_403_FORBIDDEN)

        if borrow_request.fine_amount <= 0:
            return Response({"error": "No fine is due for this borrow request."}, status=status.HTTP_400_BAD_REQUEST)

        if borrow_request.fine_paid:
            return Response({"error": "Fine is already marked as paid."}, status=status.HTTP_400_BAD_REQUEST)

        utr = (request.data.get('upi_transaction_id') or '').strip()
        if not utr or len(utr) < 6:
            return Response({"error": "Please enter a valid UPI Transaction / UTR ID (at least 6 characters)."}, status=status.HTTP_400_BAD_REQUEST)

        borrow_request.upi_transaction_id = utr
        borrow_request.save()
        return Response({
            "message": "UPI transaction reference submitted. Awaiting librarian verification.",
            "upi_transaction_id": borrow_request.upi_transaction_id,
        }, status=status.HTTP_200_OK)

    def patch(self, request, pk):
        if not request.user.is_librarian:
            return Response({"error": "Only librarians can verify and mark fines as paid."}, status=status.HTTP_403_FORBIDDEN)

        try:
            borrow_request = BorrowRequest.objects.get(id=pk)
        except BorrowRequest.DoesNotExist:
            return Response({"error": "Borrow request not found."}, status=status.HTTP_404_NOT_FOUND)

        if borrow_request.fine_amount <= 0:
            return Response({"error": "No fine is due for this borrow request."}, status=status.HTTP_400_BAD_REQUEST)

        borrow_request.fine_paid = True
        borrow_request.fine_paid_at = timezone.now()
        borrow_request.save()
        return Response({"message": "Fine marked as paid."}, status=status.HTTP_200_OK)

    
# Actual program of Project
import requests
from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
import json
from .forms import *
from collections import Counter, defaultdict


def get_api_base_url(request):
    return f"{request.scheme}://{request.get_host()}/api"


def get_user_from_token(access_token):
    if not access_token:
        return None
    try:
        jwt_auth = JWTAuthentication()
        validated_token = jwt_auth.get_validated_token(access_token)
        return jwt_auth.get_user(validated_token)
    except (InvalidToken, TokenError, MyUser.DoesNotExist, Exception):
        return None


def user_login(request):
    if request.method == 'POST':
        email = request.POST.get('username') or request.POST.get('email')
        password = request.POST.get('password')
        api_base = get_api_base_url(request)
        try:
            response = requests.post(f"{api_base}/login/", data={'email': email, 'password': password}, timeout=10)
        except requests.RequestException:
            messages.error(request, "Unable to connect to authentication service.")
            return render(request, 'login.html')

        if response.status_code == 200:
            data = response.json()
            request.session['access_token'] = data['Token']['access']
            request.session['refresh_token'] = data['Token']['refresh']
            user = MyUser.objects.filter(email=email).first()
            if user and user.is_librarian:
                return redirect('librarian_dashboard')
            return redirect('user_dashboard')
        else:
            messages.error(request, "Invalid email or password.")

    return render(request, 'login.html')


def user_dashboard(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/books/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch books. Please try again.")
        return redirect('login')

    if response.status_code == 200:
        books = response.json()

        # Group books by title and author
        book_data = defaultdict(lambda: {"copies": [], "img": None})
        for book in books:
            key = (book['title'], book['author'])
            book_data[key]["copies"].append({
                'id': book['id'],
                'status': "Available" if book['is_available'] else "Checked Out"
            })
            # Use the first image for the book
            if not book_data[key]["img"]:
                book_data[key]["img"] = book['img']

        # Prepare the book list with aggregated data
        book_list_with_copies = [
            {
                'title': title,
                'author': author,
                'img': data["img"],
                'count': len(data["copies"]),
                'copies': data["copies"]
            }
            for (title, author), data in book_data.items()
        ]

        return render(request, 'user_dashboard.html', {'books': book_list_with_copies, 'user': user})

    elif response.status_code == 401:
        messages.error(request, "Unauthorized access. Please log in.")
        return redirect('login')
    elif response.status_code == 403:
        messages.error(request, "Forbidden access.")
        return redirect('login')
    elif response.status_code == 500:
        messages.error(request, "An error occurred while fetching books.")
        return redirect('login')
    else:
        messages.error(request, "Unable to fetch books. Please try again.")
        return redirect('login')


def librarian_dashboard(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/books/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch books. Please try again.")
        return redirect('login')
    
    if response.status_code == 200:
        books = response.json()

        book_counts = Counter((book['title'], book['author']) for book in books)
        present_counts = Counter((book['title'], book['author']) for book in books if book['is_available'])

        book_list_with_counts = []
        for (title, author), count in book_counts.items():
            present = present_counts.get((title, author), 0) 
            book_list_with_counts.append({
                'title': title,
                'author': author,
                'count': count,
                'present': present
            })

        return render(request, 'books.html', {
            'books': book_list_with_counts,
            'user': user
        })

    elif response.status_code == 401:
        messages.error(request, "Unauthorized access. Please log in.")
        return redirect('login')
    elif response.status_code == 403:
        messages.error(request, "Forbidden access.")
        return redirect('login')
    elif response.status_code == 500:
        messages.error(request, "An error occurred while fetching books.")
        return redirect('login')
    else:
        messages.error(request, "Unable to fetch books. Please try again.")
        return redirect('login')


def avilabelBooks(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/books/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch books. Please try again.")
        return redirect('login')

    if response.status_code == 200:
        books = response.json()
        available_books = [book for book in books if book['is_available']]
        unavailable_books = [book for book in books if not book['is_available']]
        return render(request, 'avilabelBooks.html', {
            'books': available_books,
            'unavailable_books': unavailable_books,
            'user': user,
        })
    messages.error(request, "Unable to fetch books. Please log in again.")
    return redirect('login')


def create_borrow_request(request, book_id):
    if request.method != 'POST':
        return JsonResponse({"error": "Invalid request method."}, status=405)

    access_token = request.session.get('access_token')
    if not access_token or not get_user_from_token(access_token):
        return JsonResponse({"error": "Authentication required. Please log in."}, status=401)

    try:
        body_data = json.loads(request.body)
    except (json.JSONDecodeError, TypeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    start_date = body_data.get('start_date')
    end_date = body_data.get('end_date')
    if not start_date or not end_date:
        return JsonResponse({"error": "Start date and end date are required."}, status=400)

    headers = {'Authorization': f'Bearer {access_token}'}
    payload = {
        "book": book_id,
        "start_date": start_date,
        "end_date": end_date,
    }
    api_base = get_api_base_url(request)
    try:
        response = requests.post(f"{api_base}/requestbook/", headers=headers, json=payload, timeout=10)
    except requests.RequestException:
        return JsonResponse({"error": "Unable to reach booking service."}, status=503)

    if response.status_code == 201:
        return JsonResponse({"message": "Borrow request created successfully!"}, status=201)

    try:
        err_data = response.json()
        if isinstance(err_data, dict):
            if "error" in err_data:
                err_msg = err_data["error"]
            elif "non_field_errors" in err_data:
                err_msg = " ".join(err_data["non_field_errors"])
            else:
                err_msg = "; ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in err_data.items())
        elif isinstance(err_data, list):
            err_msg = " ".join(str(x) for x in err_data)
        else:
            err_msg = str(err_data)
    except ValueError:
        err_msg = "Failed to create borrow request."
    return JsonResponse({"error": err_msg}, status=response.status_code)


def register_user(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        name = request.POST.get('name')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')
        payload = {
            "email": email,
            "name": name,
            "password": password,
            "password2": password2,
        }
        api_base = get_api_base_url(request)
        try:
            response = requests.post(f"{api_base}/registre/", json=payload, timeout=10)
        except requests.RequestException:
            messages.error(request, "Unable to connect to registration service.")
            return render(request, "register.html")

        if response.status_code == 201:
            messages.success(request, "Account created successfully! You can now log in.")
            return redirect('login')
        else:
            try:
                errors = response.json()
                if isinstance(errors, dict):
                    for field, msgs in errors.items():
                        msg_text = ", ".join(msgs) if isinstance(msgs, list) else str(msgs)
                        messages.error(request, f"{field}: {msg_text}")
                else:
                    messages.error(request, str(errors))
            except ValueError:
                messages.error(request, "Registration failed. Please check your details.")
    return render(request, "register.html")


def edit_profile(request, id=None):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    if id is None:
        id = user.id
    elif id != user.id and not user.is_librarian:
        messages.error(request, "You are not authorized to edit another user's profile.")
        return redirect('profile')

    usp = get_object_or_404(MyUser, id=id)
    user_profile = profile.objects.filter(user=usp).first()

    if request.method == "POST":
        user_form = UserForm(request.POST, instance=usp)
        profile_form = ModelForm(request.POST, instance=user_profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            prof = profile_form.save(commit=False)
            prof.user = usp
            prof.save()

            messages.success(request, "Your profile has been updated!")
            return redirect('profile')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        user_form = UserForm(instance=usp)
        profile_form = ModelForm(instance=user_profile)

    context = {
        'user_form': user_form,
        'profile_form': profile_form,
        'user': user,
    }
    return render(request, 'edit_profile.html', context)


def listofbook(request, name):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    
    try:
        response = requests.get(f"{api_base}/books/", headers=headers, timeout=10)
        
        if response.status_code == 200:
            books = response.json()
            matched_books = [book for book in books if (book.get('title') or '').lower() == name.lower()]

            if matched_books:
                return render(request, 'booklist.html', {'books': matched_books, 'user': user})
            else:
                return render(request, 'booklist.html', {'error': "No books found matching the title.", 'user': user})
        else:
            return render(request, 'booklist.html', {'error': "Failed to retrieve books. Please try again later.", 'user': user})
    
    except requests.exceptions.RequestException as e:
        return render(request, 'booklist.html', {'error': f"An error occurred: {str(e)}", 'user': user})


def AddBook(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    if request.method == "POST":
        form = AddBookForm(request.POST)
        if form.is_valid():
            headers = {'Authorization': f'Bearer {access_token}'}
            data = form.cleaned_data
            api_base = get_api_base_url(request)
            try:
                response = requests.post(f"{api_base}/AddBook/", headers=headers, json=data, timeout=10)
                if response.status_code == 201:
                    messages.success(request, "Book added successfully!")
                    return redirect('librarian_dashboard')
                else:
                    messages.error(request, f"Failed to add book: {response.text}")
            except requests.RequestException:
                messages.error(request, "Unable to reach book creation service.")
    else:
        form = AddBookForm()

    return render(request, 'add_book.html', {'form': form, 'user': user})


def borrow_history_user(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')
    
    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/History/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch borrow history.")
        return render(request, 'borrow_history.html', {"pending_history": [], "user": user})
    
    if response.status_code == 200:
        history = response.json()
        pending_history = [h for h in history if h.get('status') == 'Pending']
        return render(request, 'borrow_history.html', {"pending_history": pending_history, "user": user})
    
    return render(request, 'borrow_history.html', {"pending_history": [], "user": user})


def IssuedBook(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/History/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch issued books.")
        return render(request, 'IssuedBook.html', {"approved_history": [], "user": user})
    
    if response.status_code == 200:
        history = response.json()
        approved_history = [h for h in history if h.get('status') == 'Approved'] 
        return render(request, 'IssuedBook.html', {"approved_history": approved_history, "user": user})

    messages.error(request, "Unable to fetch issued books.")
    return redirect('login')


def profile_view(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')
    
    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/profile/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch profile. Please try again.")
        return redirect('login')

    if response.status_code == 200:
        profiles = response.json()
        pro = profiles.get("email")
        val = profile.objects.filter(user__email=pro).first()
        if val is None:
            return redirect('update')
        return render(request, 'profile.html', {"user": user, "profile_data": profiles, "pro": val})
    elif response.status_code == 401:
        messages.error(request, "Unauthorized access. Please log in.")
        return redirect('login')
    elif response.status_code == 403:
        messages.error(request, "Forbidden access.")
        return redirect('login')    
    elif response.status_code == 404:
        return redirect('update')
    else:
        messages.error(request, "Unable to fetch profile. Please try again.")
        return redirect('login')


def download_borrow_history(request, user_email=None):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        if user_email is None:
            response = requests.get(f"{api_base}/download/", headers=headers, timeout=10)
        else:
            response = requests.get(f"{api_base}/download/{user_email}/", headers=headers, timeout=10)
    except requests.RequestException:
        return render(request, "borrow_history.html", {'error': "Unable to download borrow history.", 'user': user})
    
    if response.status_code == 200:
        response_content = HttpResponse(
            response.content,
            content_type='text/csv'
        )
        filename = f"borrow_history_{user_email}.csv" if user_email else "borrow_history.csv"
        response_content['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response_content

    return render(request, "borrow_history.html", {'error': "Unable to download borrow history.", 'user': user})


def request_approval(request, pk):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    if request.method != 'POST':
        return redirect('user_history')

    action = request.POST.get('action')
    if not action:
        messages.error(request, "No action specified.")
        return redirect('user_history')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.patch(f"{api_base}/approval/{pk}", headers=headers, data={'status': action}, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to update borrow request.")
        return redirect('user_history')

    if response.status_code == 200:
        messages.success(request, "Borrow request updated successfully!")
        if action == BorrowRequest.DENIED:
            return redirect('user_history')
        return redirect('IssuedBook')

    messages.error(request, f"Failed to update borrow request: {response.text}")
    return redirect('user_history')


def search_books(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    query = request.GET.get('q', '').strip()
    if user.is_librarian:
        books = Book.objects.all()
    else:
        books = Book.objects.filter(is_available=True)

    if query:
        books = books.filter(title__icontains=query) | books.filter(author__icontains=query)

    return render(request, 'booklist.html', {'books': books, 'query': query, 'user': user})


def generate_upi_qr(upi_id, upi_name, amount, note):
    upi_uri = (
        f"upi://pay?pa={quote(upi_id, safe='@')}&pn={quote(upi_name)}"
        f"&am={float(amount):.2f}&cu=INR&tn={quote(note)}"
    )
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(upi_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return upi_uri, f"data:image/png;base64,{qr_b64}"


def fines_view(request):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.get(f"{api_base}/History/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to fetch fine details.")
        return render(request, 'fines.html', {"fines": [], "total_unpaid_fine": 0, "user": user})

    upi_id = getattr(django_settings, 'LIBRARY_UPI_ID', 'library@upi')
    upi_name = getattr(django_settings, 'LIBRARY_UPI_NAME', 'Library Management')
    fine_per_day = getattr(django_settings, 'FINE_PER_DAY', 10)
    custom_qr_image = getattr(django_settings, 'LIBRARY_QR_IMAGE', '')

    if response.status_code == 200:
        history = response.json()
        fines = []
        total_unpaid_fine = 0
        for h in history:
            if h.get('fine_amount', 0) > 0 or h.get('status') == 'Approved':
                item = dict(h)
                if item.get('fine_amount', 0) > 0 and not item.get('fine_paid'):
                    total_unpaid_fine += item['fine_amount']
                    upi_uri, qr_data_uri = generate_upi_qr(
                        upi_id,
                        upi_name,
                        item['fine_amount'],
                        f"Library Fine #{item['id']}"
                    )
                    item['upi_uri'] = upi_uri
                    item['qr_data_uri'] = qr_data_uri
                fines.append(item)

        return render(request, 'fines.html', {
            "fines": fines,
            "total_unpaid_fine": total_unpaid_fine,
            "fine_per_day": fine_per_day,
            "upi_id": upi_id,
            "upi_name": upi_name,
            "custom_qr_image": custom_qr_image,
            "user": user,
        })

    messages.error(request, "Unable to load fines. Please log in again.")
    return redirect('login')


def submit_upi_payment(request, pk):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    if request.method != 'POST':
        return redirect('fines')

    utr = (request.POST.get('upi_transaction_id') or '').strip()
    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.post(
            f"{api_base}/fines/{pk}/pay/",
            headers=headers,
            json={"upi_transaction_id": utr},
            timeout=10,
        )
    except requests.RequestException:
        messages.error(request, "Unable to reach payment service.")
        return redirect('fines')

    if response.status_code == 200:
        messages.success(request, "UPI Transaction ID submitted! The librarian will verify and clear your fine.")
    else:
        try:
            err = response.json().get("error", "Failed to submit UPI reference.")
        except ValueError:
            err = "Failed to submit UPI reference."
        messages.error(request, err)
    return redirect('fines')


def mark_fine_paid(request, pk):
    access_token = request.session.get('access_token')
    user = get_user_from_token(access_token)
    if not user:
        request.session.pop('access_token', None)
        return redirect('login')

    if request.method != 'POST':
        return redirect('fines')

    headers = {'Authorization': f'Bearer {access_token}'}
    api_base = get_api_base_url(request)
    try:
        response = requests.patch(f"{api_base}/fines/{pk}/pay/", headers=headers, timeout=10)
    except requests.RequestException:
        messages.error(request, "Unable to update fine status.")
        return redirect('fines')

    if response.status_code == 200:
        messages.success(request, "Fine verified and marked as Paid!")
    else:
        try:
            err = response.json().get("error", "Failed to mark fine as paid.")
        except ValueError:
            err = "Failed to mark fine as paid."
        messages.error(request, err)
    return redirect('fines')


def custom_logout(request):
    request.session.flush()
    return redirect('login')    