from django.shortcuts import render
from django.db import connection, DatabaseError
from django.db.models import Count
from django.http import JsonResponse

from accounts.models import (
    DataRepository, compute_site_hcc, COVERAGE_CLASS_LABELS,
    COVERAGE_CLASS_RANGES, COVERAGE_CLASS_DESCRIPTIONS, NATIONAL_HCC_AVERAGE,
)
from accounts.visualization_data import composition_summary


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
    except DatabaseError:
        return JsonResponse({'status': 'unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})

def landing_page(request):
    """Render the landing page"""
    return render(request, 'landing_page.html')


def public_dashboard(request):
    """Render the public dashboard page."""
    # "Hide from map" keeps a survey off the whole public page, not only its map.
    batches = (DataRepository.objects.active().filter(is_map_visible=True).select_related('user')
               .annotate(transect_count=Count('transects'))
               .prefetch_related('images', 'transects__images')
               .order_by('-survey_date', '-created_at', '-pk'))

    surveys = []
    for batch in batches:
        # Reuse saved classes for composition; HCC uses the canonical site calculation.
        all_point_classes = []
        for image in batch.images.all():
            if image.point_classes:
                all_point_classes.extend(image.point_classes)
        
        # Site HCC = mean of the transect means (transect = replicate).
        site = compute_site_hcc(batch)
        coverage = site['site_percent']
        if coverage is None:
            coverage_value = None
            coverage_class = None
        else:
            coverage_value = float(coverage)
            coverage_class = site['coverage_class']

        class_distribution = {item['label']: {'count': item['count'], 'percentage': item['value'], 'color': item['color']}
                              for item in composition_summary(all_point_classes)}

        surveys.append({
            'id': batch.pk,
            'name': batch.name,
            'createdAt': batch.created_at.isoformat(),
            'transectCount': batch.transect_count,
            'area': batch.area_name,
            'surveyors': batch.surveyor_names or 'Not set',
            'lat': float(batch.latitude) if batch.latitude is not None else None,
            'lng': float(batch.longitude) if batch.longitude is not None else None,
            'date': batch.survey_date.isoformat(),
            'coverage': coverage_value,
            'classCode': coverage_class,
            'classDistribution': class_distribution,
        })

    last_updated = batches[0].survey_date if batches else None

    context = {
        'dashboard_surveys': surveys,
        'last_updated': last_updated,
        'national_hcc_average': NATIONAL_HCC_AVERAGE,
        'coverage_guide': [
            {'code': code, 'label': label, 'range': COVERAGE_CLASS_RANGES[code],
             'description': COVERAGE_CLASS_DESCRIPTIONS[code]}
            for code, label in COVERAGE_CLASS_LABELS.items()
        ],
    }

    return render(request, 'public_dashboard.html', context)
