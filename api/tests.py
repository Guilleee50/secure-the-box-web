"""
Cada ataque que funcionaba contra la plataforma, convertido en test.

    python manage.py test --settings=core.settings_test
"""
import hashlib
import hmac
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone

from api.models import Flag, Maquina

REGISTRAR = '/api/v1/flags/registrar/'
CANJEAR = '/api/v1/flags/canjear/'
CLAVE = 'Clave-larga-1'


def firmar(maquina, hace=0):
    """FLAG bien firmada, generada hace `hace` segundos (negativo = en el futuro)."""
    mensaje = f'{maquina}-{int(time.time() - hace)}'
    firma = hmac.new(settings.FLAG_SECRET.encode(), mensaje.encode(), hashlib.sha256).hexdigest()
    return f'STB-{mensaje}-{firma}'


class Base(TestCase):
    def setUp(self):
        cache.clear()  # El límite de peticiones se guarda en la caché
        self.facil = Maquina.objects.create(nombre='facil', puntos=50, dificultad='Fácil')
        self.dificil = Maquina.objects.create(nombre='dificil', puntos=300, dificultad='Difícil')
        self.ana, self.c_ana = self.crear_usuario('ana')
        self.luis, self.c_luis = self.crear_usuario('luis')

    def crear_usuario(self, nombre):
        usuario = User.objects.create_user(nombre, password=CLAVE)
        cliente = Client()
        cliente.force_login(usuario, backend='django.contrib.auth.backends.ModelBackend')
        return usuario, cliente

    def post(self, cliente, url, datos, **extra):
        return cliente.post(url, datos, content_type='application/json',
                            secure=True, HTTP_HOST='localhost', **extra)

    def registrar(self, flag, maquina, **extra):
        return self.post(Client(), REGISTRAR, {'flag': flag, 'maquina': maquina}, **extra)

    def canjear(self, cliente, flag):
        return self.post(cliente, CANJEAR, {'flag': flag})

    def puntos(self, usuario):
        usuario.profile.refresh_from_db()
        return usuario.profile.puntos_totales


class FlagsTest(Base):
    def test_flujo_normal_suma_los_puntos(self):
        flag = firmar('facil')
        self.assertEqual(self.registrar(flag, 'facil').status_code, 201)
        self.assertEqual(self.canjear(self.c_ana, flag).status_code, 200)
        self.assertEqual(self.puntos(self.ana), 50)

    def test_firma_cambiada(self):
        flag = firmar('facil')
        flag = flag[:-1] + ('0' if flag[-1] != '0' else '1')
        self.assertEqual(self.registrar(flag, 'facil').status_code, 400)

    def test_canjear_exige_sesion(self):
        flag = firmar('facil')
        self.registrar(flag, 'facil')
        self.assertIn(self.canjear(Client(), flag).status_code, (401, 403))

    def test_canjear_una_flag_sin_registrar(self):
        self.assertEqual(self.canjear(self.c_ana, firmar('facil')).status_code, 400)

    def test_una_flag_vale_una_sola_vez(self):
        flag = firmar('facil')
        self.registrar(flag, 'facil')
        self.canjear(self.c_ana, flag)
        self.assertEqual(self.canjear(self.c_luis, flag).status_code, 400)
        self.assertEqual(self.puntos(self.luis), 0)

    def test_caducada(self):
        self.assertEqual(self.registrar(firmar('facil', hace=31 * 60), 'facil').status_code, 400)

    def test_ataque_flag_del_futuro(self):
        flag = firmar('facil', hace=-10 * 24 * 3600)
        self.assertEqual(self.registrar(flag, 'facil').status_code, 400)

    def test_reloj_del_cliente_algo_adelantado(self):
        self.assertEqual(self.registrar(firmar('facil', hace=-20), 'facil').status_code, 201)

    def test_ataque_flag_facil_registrada_como_dificil(self):
        flag = firmar('facil')
        self.assertEqual(self.registrar(flag, 'dificil').status_code, 400)
        self.canjear(self.c_ana, flag)
        self.assertEqual(self.puntos(self.ana), 0)

    def test_ataque_flag_olvidada_no_bloquea_la_maquina(self):
        self.registrar(firmar('facil', hace=60), 'facil')
        Flag.objects.update(creada_en=timezone.now() - timedelta(minutes=31))
        self.assertEqual(self.registrar(firmar('facil'), 'facil').status_code, 201)

    def test_ataque_api_antigua_retirada(self):
        r = self.post(Client(), '/api/v1/validar/',
                      {'api_key': self.ana.profile.api_key, 'maquina': 'dificil'})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.puntos(self.ana), 0)


class ProxyTest(Base):
    """Todo llega desde nginx (REMOTE_ADDR igual); la IP real, al final de X-Forwarded-For."""

    def login(self, usuario, clave, ip):
        return Client().post(
            '/account/login/',
            {'auth-username': usuario, 'auth-password': clave, 'login_view-current_step': 'auth'},
            secure=True, HTTP_HOST='localhost', REMOTE_ADDR='127.0.0.1', HTTP_X_FORWARDED_FOR=ip)

    def assertBloqueado(self, r):
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r['Location'].startswith('/lockout/'), r['Location'])

    def assertEntra(self, r):
        self.assertEqual((r.status_code, r['Location']), (302, '/'))

    def test_cinco_fallos_bloquean(self):
        for _ in range(5):
            r = self.login('ana', 'mala', '203.0.113.9')
        self.assertBloqueado(r)
        self.assertBloqueado(self.login('ana', CLAVE, '203.0.113.9'))

    def test_ataque_dejar_fuera_a_los_demas(self):
        for _ in range(6):
            self.login('noexiste', 'mala', '203.0.113.9')
        self.assertEntra(self.login('ana', CLAVE, '198.51.100.7'))

    def test_ataque_dejar_fuera_a_un_usuario_concreto(self):
        for _ in range(6):
            self.login('ana', 'mala', '203.0.113.9')
        self.assertEntra(self.login('ana', CLAVE, '198.51.100.7'))

    def test_ataque_ip_inventada_no_evita_el_bloqueo(self):
        for n in range(5):
            r = self.login('ana', 'mala', f'10.0.0.{n}, 203.0.113.9')
        self.assertBloqueado(r)

    def test_ataque_ip_inventada_no_evita_el_limite_de_peticiones(self):
        codigos = [self.registrar('mala', 'facil', HTTP_X_FORWARDED_FOR=f'10.0.0.{n}, 203.0.113.9').status_code
                   for n in range(26)]
        self.assertEqual(codigos[:25], [400] * 25)
        self.assertEqual(codigos[25], 429)
