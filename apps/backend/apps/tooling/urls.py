from django.urls import path
from . import views, write_views

urlpatterns = [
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
    path("settings/", views.SettingsView.as_view()),
]
