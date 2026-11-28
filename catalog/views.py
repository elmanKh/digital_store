from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import Cart, Order, OrderItem, Product


def index(request):
    products = Product.objects.filter(is_active=True)
    lang = request.GET.get("lang", "en")
    if lang not in ("en", "az"):
        lang = "en"

    context = {
        "products": products,
        "lang": lang,
    }
    return render(request, "index.html", context)


@require_POST
def register(request):
    lang = request.POST.get("lang") or request.GET.get("lang") or "en"
    if lang not in ("en", "az"):
        lang = "en"

    username = (request.POST.get("username") or "").strip()
    email = (request.POST.get("email") or "").strip()
    password = request.POST.get("password") or ""

    if not username or not password:
        messages.error(
            request,
            "İstifadəçi adı və şifrə mütləqdir." if lang == "az" else "Username and password are required.",
        )
        return redirect(f"/?lang={lang}")

    if User.objects.filter(username__iexact=username).exists():
        messages.error(
            request,
            "Bu istifadəçi adı artıq mövcuddur." if lang == "az" else "This username is already taken.",
        )
        return redirect(f"/?lang={lang}")

    user = User.objects.create_user(username=username, email=email, password=password)
    login(request, user)
    messages.success(
        request,
        "Qeydiyyat uğurla tamamlandı və daxil oldunuz." if lang == "az" else "Registration successful. You are now logged in.",
    )
    return redirect(f"/?lang={lang}")


@require_POST
def create_order(request):
    lang = request.POST.get("lang") or request.GET.get("lang") or "en"
    if lang not in ("en", "az"):
        lang = "en"

    buyer_email = (request.POST.get("email") or "").strip()
    product_id_raw = (request.POST.get("product_id") or "").strip()
    source_mode = (request.POST.get("source_mode") or "single").strip()

    if not buyer_email:
        messages.error(
            request,
            "Zəhmət olmasa, düzgün e-poçt ünvanı daxil edin." if lang == "az" else "Please enter a valid email address.",
        )
        return redirect(f"/?lang={lang}")

    items_to_create = []
    total_amount = Decimal("0.00")

    if source_mode == "cart":
        cart_qs = Cart.objects.select_related("product")
        if request.user.is_authenticated:
            cart_qs = cart_qs.filter(user=request.user)
        elif request.session.session_key:
            cart_qs = cart_qs.filter(session_key=request.session.session_key)
        else:
            cart_qs = Cart.objects.none()

        for cart_item in cart_qs:
            if cart_item.product and cart_item.product.is_active:
                unit_price = Decimal(str(cart_item.product.price))
                qty = max(1, int(cart_item.quantity or 1))
                items_to_create.append((cart_item.product, qty, unit_price))
                total_amount += unit_price * qty

        if not items_to_create:
            messages.error(
                request,
                "Səbət boşdur və ya məhsullar aktiv deyil." if lang == "az" else "Your cart is empty or products are inactive.",
            )
            return redirect(f"/?lang={lang}")
    else:
        try:
            product_id = int(product_id_raw)
        except (ValueError, TypeError):
            messages.error(
                request,
                "Məhsul seçimi yanlışdır." if lang == "az" else "Invalid product selection.",
            )
            return redirect(f"/?lang={lang}")

        product = get_object_or_404(Product, id=product_id, is_active=True)
        try:
            unit_price = Decimal(str(product.price))
        except InvalidOperation:
            unit_price = Decimal("0.00")
        items_to_create.append((product, 1, unit_price))
        total_amount = unit_price

    order_kwargs = {
        "buyer_email": buyer_email,
        "total_amount": total_amount,
    }
    model_fields = {f.name for f in Order._meta.get_fields()}
    if "user" in model_fields and request.user.is_authenticated:
        order_kwargs["user"] = request.user
    if "email" in model_fields and "buyer_email" not in model_fields:
        order_kwargs.pop("buyer_email", None)
        order_kwargs["email"] = buyer_email
    if "total_price" in model_fields and "total_amount" not in model_fields:
        order_kwargs.pop("total_amount", None)
        order_kwargs["total_price"] = total_amount

    order = Order.objects.create(**order_kwargs)

    order_item_fields = {f.name for f in OrderItem._meta.get_fields()}
    for prod, qty, unit_price in items_to_create:
        item_kwargs = {"order": order, "product": prod, "quantity": qty}
        if "price" in order_item_fields:
            item_kwargs["price"] = unit_price
        elif "unit_price" in order_item_fields:
            item_kwargs["unit_price"] = unit_price
        OrderItem.objects.create(**item_kwargs)

    messages.success(
        request,
        f"Sifariş #{order.id} qeydə alındı ({buyer_email})." if lang == "az" else f"Order #{order.id} recorded ({buyer_email}).",
    )
    return redirect(f"/?lang={lang}")