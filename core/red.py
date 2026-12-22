from django.conf import settings


def ip_cliente(request):
    """
    IP real del cliente detrás de NUM_PROXIES proxies de confianza.

    Cada proxy añade una IP al final de X-Forwarded-For, así que se cuenta desde el
    final: lo que haya antes lo puede haber escrito el propio cliente.
    """
    remota = request.META.get('REMOTE_ADDR')
    cabecera = request.META.get('HTTP_X_FORWARDED_FOR')
    if settings.NUM_PROXIES == 0 or not cabecera:
        return remota
    ips = [ip.strip() for ip in cabecera.split(',')]
    return ips[-min(settings.NUM_PROXIES, len(ips))]
