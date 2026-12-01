import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth import get_user_model

User = get_user_model()

# Criar superuser se não existir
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
    print(f"✅ Superuser criado: admin@rilhos.com / RilhosAdmin2024!")
else:
    print("✅ Superuser já existe")

# Criar usuário fotógrafo de teste
if not User.objects.filter(email='fotografo@rilhos.com').exists():
    user = User.objects.create_user(
        email='fotografo@rilhos.com',
        password='FotoRilhos2024!',
        first_name='Fotógrafo',
        last_name='Teste'
    )
    user.is_photographer = True
    user.save()
    print(f"✅ Fotógrafo criado: fotografo@rilhos.com / FotoRilhos2024!")
else:
    print("✅ Fotógrafo já existe")
