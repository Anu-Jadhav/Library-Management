from django.urls import path
from .views import *
urlpatterns = [
    # Api Path
    path('registre/',RegisterApiView.as_view(),name="registre"),
    path('login/',LoginApiView.as_view(),name="Login"),
    path('books/',BooksAPIView.as_view(),name="books"),
    path('profile/',ProfileApiView.as_view(),name="api_profile"),
    path('AddBook/',BookCreateAPIView.as_view(),name="api_AddBook"),
    path('passchange/',PasschangeApi.as_view(),name="passchange"),
    path('requestbook/',BorrowRequestCreateAPIView.as_view(),name="request"),
    path('approval/<int:pk>',BorrowRequestApprovalAPIView.as_view(),name="approvale"), 
    path('History/',BorrowHistoryAPIView.as_view(),name="history"), 
    path('fines/<int:pk>/pay/', FinePaymentAPIView.as_view(), name="api_fine_pay"),
    path('download/<str:user_email>/', DownloadBorrowHistoryCSV.as_view(), name='api_download'), 
    path('download/', DownloadBorrowHistoryCSV.as_view(), name='api_download'), 
        
]