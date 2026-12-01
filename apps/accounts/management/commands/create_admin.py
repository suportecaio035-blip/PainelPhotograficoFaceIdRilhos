from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

User = get_user_model()


class Command(BaseCommand):
    help = 'Cria usuários admin e fotógrafo padrão'

    def handle(self, *args, **options):
        # Admin principal
        if not User.objects.filter(email='admin@rilhos.com').exists():
            user = User.objects.create_superuser(
                email='admin@rilhos.com',
                password='RilhosAdmin2024!',
                first_name='Admin',
                last_name='Rilhos'
            )
            user.is_photographer = True
            user.is_admin = True
            user.save()
            self.stdout.write(self.style.SUCCESS('✅ Superuser: admin@rilhos.com / RilhosAdmin2024!'))
        else:
            self.stdout.write('✅ Superuser já existe')

        # Fotógrafo de teste
        if not User.objects.filter(email='fotografo@rilhos.com').exists():
            user = User.objects.create_user(
                email='fotografo@rilhos.com',
                password='FotoRilhos2024!',
                first_name='Fotógrafo',
                last_name='Teste'
            )
            user.is_photographer = True
            user.save()
            self.stdout.write(self.style.SUCCESS('✅ Fotógrafo: fotografo@rilhos.com / FotoRilhos2024!'))
        else:
            self.stdout.write('✅ Fotógrafo já existe')