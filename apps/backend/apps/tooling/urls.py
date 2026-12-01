from django.urls import path
from . import views, write_views, file_views

urlpatterns = [
    path("fixtures/<int:fixture_id>/revisions/<int:revision_id>/files/<int:file_id>/download/", file_views.RevisionFileDownloadView.as_view()),
    path("fixtures/<int:fixture_id>/revisions/<int:revision_id>/download/", file_views.RevisionZipDownloadView.as_view()),
    path("fixtures/<int:fixture_id>/images/", file_views.ReferenceImagesView.as_view()),
    path("fixtures/<int:fixture_id>/images/<int:image_id>/content/", file_views.ReferenceImageContentView.as_view()),
    path("fixtures/<int:fixture_id>/images/<int:image_id>/remove/", file_views.ReferenceImageRemoveView.as_view()),
    path("fixtures/create/", write_views.CreateFixtureView.as_view()),
    path("fixtures/<int:fixture_id>/edit/", write_views.UpdateFixtureView.as_view()),
    path("fixtures/<int:fixture_id>/revisions/", write_views.CreateRevisionView.as_view()),
    path("fixtures/", views.FixtureListView.as_view()),
    path("fixtures/<int:fixture_id>/", views.FixtureDetailView.as_view()),
    path("fixtures/<int:fixture_id>/activity/", views.FixtureActivityView.as_view()),
    path("fixtures/<int:fixture_id>/activation/", views.FixtureActivationView.as_view()),
    path("summary/", views.SummaryView.as_view()),
    path("catalog/business-units/", views.BusinessUnitsView.as_view()),
    path("catalog/part-numbers/", views.PartNumbersView.as_view()),
    path("naming-preview/", views.NamingPreviewView.as_view()),
    path("settings/preview/", views.SettingsPreviewView.as_view()),
    path("settings/network-test/", views.SettingsNetworkTestView.as_view()),
    path("settings/storage-test/", views.SettingsStorageTestView.as_view()),
    path("settings/", views.SettingsView.as_view()),
]
