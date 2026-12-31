from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Order, Product, WishlistItem, OrderItem, Review


class StoreSecurityTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="user_one", password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="user_two", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Test Product",
            price=Decimal("500.00"),
            description="Product for automated testing",
            stock=10,
        )

        self.order = Order.objects.create(
            user=self.other_user,
            customer_name="Test Customer",
            email="test@example.com",
            phone="9876543210",
            address="Test Address",
            total_amount=Decimal("500.00"),
        )

    def test_anonymous_user_cannot_access_wishlist(self):
        response = self.client.get(reverse("view_wishlist"))

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.url)

    def test_authenticated_user_can_access_own_wishlist(self):
        self.client.login(username="user_one", password="testpassword123")

        WishlistItem.objects.create(user=self.user, product=self.product)

        response = self.client.get(reverse("view_wishlist"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["wishlist_items"]), 1)

    def test_user_cannot_view_another_users_order_success(self):
        self.client.login(username="user_one", password="testpassword123")

        response = self.client.get(reverse("order_success", args=[self.order.id]))

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_view_another_users_order_detail(self):
        self.client.login(username="user_one", password="testpassword123")

        response = self.client.get(reverse("order_detail", args=[self.order.id]))

        self.assertEqual(response.status_code, 404)

    def test_user_cannot_cancel_another_users_order(self):
        self.client.login(username="user_one", password="testpassword123")

        response = self.client.post(reverse("cancel_order", args=[self.order.id]))

        self.assertEqual(response.status_code, 404)

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "Pending")


class CartTests(TestCase):

    def setUp(self):
        self.product = Product.objects.create(
            name="Cart Test Product",
            price=Decimal("250.00"),
            description="Product for cart testing",
            stock=5,
        )

    def test_add_product_to_cart(self):
        response = self.client.post(
            reverse("add_to_cart", args=[self.product.id]), {"quantity": 2}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["cart"][str(self.product.id)], 2)

    def test_add_invalid_quantity_to_cart(self):
        response = self.client.post(
            reverse("add_to_cart", args=[self.product.id]), {"quantity": "invalid"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertNotIn("cart", self.client.session)

    def test_cannot_add_more_than_available_stock(self):
        self.client.post(
            reverse("add_to_cart", args=[self.product.id]), {"quantity": 4}
        )

        self.client.post(
            reverse("add_to_cart", args=[self.product.id]), {"quantity": 2}
        )

        self.assertEqual(self.client.session["cart"][str(self.product.id)], 4)

    def test_update_cart_quantity(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        response = self.client.post(
            reverse("update_cart", args=[self.product.id]), {"quantity": 4}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["cart"][str(self.product.id)], 4)

    def test_remove_product_from_cart(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 1}
        session.save()

        response = self.client.post(reverse("remove_from_cart", args=[self.product.id]))

        self.assertEqual(response.status_code, 302)
        self.assertNotIn(str(self.product.id), self.client.session["cart"])


class CheckoutTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="checkout_user", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Checkout Product",
            price=Decimal("500.00"),
            description="Product for checkout testing",
            stock=10,
        )

        self.client.login(username="checkout_user", password="testpassword123")

    def test_successful_checkout_creates_order(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        response = self.client.post(
            reverse("checkout"),
            {
                "customer_name": "Test Customer",
                "email": "test@example.com",
                "phone": "9876543210",
                "address": "Test Address",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Order.objects.filter(user=self.user).exists())

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)

        order = Order.objects.get(user=self.user)
        self.assertEqual(order.total_amount, Decimal("1000.00"))
        self.assertEqual(order.items.count(), 1)

    def test_checkout_rejects_empty_cart(self):
        response = self.client.get(reverse("checkout"))

        self.assertRedirects(response, reverse("view_cart"))
        self.assertFalse(Order.objects.filter(user=self.user).exists())

    def test_checkout_rejects_insufficient_stock(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 5}
        session.save()

        self.product.stock = 2
        self.product.save()

        response = self.client.post(
            reverse("checkout"),
            {
                "customer_name": "Test Customer",
                "email": "test@example.com",
                "phone": "9876543210",
                "address": "Test Address",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 2)

    def test_save10_coupon_applies(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        response = self.client.post(
            reverse("checkout"), {"apply_coupon": "1", "coupon_code": "SAVE10"}
        )

        self.assertRedirects(response, reverse("checkout"))
        self.assertEqual(self.client.session["coupon_code"], "SAVE10")

        response = self.client.get(reverse("checkout"))
        self.assertEqual(response.context["discount"], Decimal("100.00"))
        self.assertEqual(response.context["final_total"], Decimal("900.00"))

    def test_save20_coupon_applies(self):
        self.product.price = Decimal("1000.00")
        self.product.save()

        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        self.client.post(
            reverse("checkout"), {"apply_coupon": "1", "coupon_code": "SAVE20"}
        )

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.context["discount"], Decimal("400.00"))
        self.assertEqual(response.context["final_total"], Decimal("1600.00"))

    def test_invalid_coupon_is_rejected(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        self.client.post(
            reverse("checkout"), {"apply_coupon": "1", "coupon_code": "INVALID"}
        )

        self.assertNotIn("coupon_code", self.client.session)

    def test_coupon_rejected_after_previous_order(self):
        Order.objects.create(
            user=self.user,
            customer_name="Previous Customer",
            email="previous@example.com",
            phone="9876543210",
            address="Previous Address",
            total_amount=Decimal("500.00"),
        )

        session = self.client.session
        session["cart"] = {str(self.product.id): 2}
        session.save()

        self.client.post(
            reverse("checkout"), {"apply_coupon": "1", "coupon_code": "SAVE10"}
        )

        self.assertNotIn("coupon_code", self.client.session)

    def test_checkout_rejects_invalid_session_quantity(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): "invalid"}
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

    def test_checkout_rejects_zero_quantity(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 0}
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

    def test_checkout_rejects_negative_quantity(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): -2}
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

    def test_checkout_handles_deleted_product(self):
        session = self.client.session
        session["cart"] = {"999999": 1}
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())

    def test_checkout_rejects_quantity_exceeding_stock(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): self.product.stock + 1}
        session.save()

        response = self.client.get(reverse("checkout"))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order.objects.filter(user=self.user).exists())


class BuyNowTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="buy_now_user", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Buy Now Product",
            price=Decimal("750.00"),
            description="Product for Buy Now testing",
            stock=10,
        )

        self.client.login(username="buy_now_user", password="testpassword123")

    def test_buy_now_creates_separate_session_cart(self):
        session = self.client.session
        session["cart"] = {"999": 3}
        session.save()

        response = self.client.post(
            reverse("buy_now", args=[self.product.id]), {"quantity": 2}
        )

        self.assertRedirects(response, reverse("checkout"))

        session = self.client.session
        self.assertEqual(session["buy_now_cart"], {str(self.product.id): 2})
        self.assertEqual(session["cart"], {"999": 3})

    def test_buy_now_rejects_invalid_quantity(self):
        response = self.client.post(
            reverse("buy_now", args=[self.product.id]), {"quantity": "invalid"}
        )

        self.assertRedirects(
            response, reverse("product_detail", args=[self.product.id])
        )

        self.assertNotIn("buy_now_cart", self.client.session)

    def test_buy_now_rejects_insufficient_stock(self):
        response = self.client.post(
            reverse("buy_now", args=[self.product.id]), {"quantity": 11}
        )

        self.assertRedirects(
            response, reverse("product_detail", args=[self.product.id])
        )

        self.assertNotIn("buy_now_cart", self.client.session)


class WishlistTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="wishlist_user", password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="other_wishlist_user", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Wishlist Product",
            price=Decimal("300.00"),
            description="Product for wishlist testing",
            stock=5,
        )

        self.client.login(username="wishlist_user", password="testpassword123")

    def test_add_product_to_wishlist(self):
        response = self.client.post(reverse("add_to_wishlist", args=[self.product.id]))

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            WishlistItem.objects.filter(user=self.user, product=self.product).exists()
        )

    def test_duplicate_wishlist_item_is_prevented(self):
        self.client.post(reverse("add_to_wishlist", args=[self.product.id]))

        self.client.post(reverse("add_to_wishlist", args=[self.product.id]))

        self.assertEqual(
            WishlistItem.objects.filter(user=self.user, product=self.product).count(), 1
        )

    def test_user_cannot_remove_another_users_wishlist_item(self):
        item = WishlistItem.objects.create(user=self.other_user, product=self.product)

        response = self.client.post(reverse("remove_from_wishlist", args=[item.id]))

        self.assertEqual(response.status_code, 404)
        self.assertTrue(WishlistItem.objects.filter(id=item.id).exists())


class ReviewTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="review_user", password="testpassword123"
        )

        self.other_user = User.objects.create_user(
            username="other_review_user", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Review Product",
            price=Decimal("500.00"),
            description="Product for review testing",
            stock=10,
        )

        self.order = Order.objects.create(
            user=self.user,
            customer_name="Review Customer",
            email="review@example.com",
            phone="9876543210",
            address="Test Address",
            total_amount=Decimal("500.00"),
        )

        self.client.login(username="review_user", password="testpassword123")

    def test_user_cannot_review_unpurchased_product(self):
        response = self.client.post(
            reverse("add_review", args=[self.product.id]),
            {"rating": 5, "comment": "Excellent product"},
        )

        self.assertRedirects(
            response, reverse("product_detail", args=[self.product.id])
        )

        self.assertFalse(
            Review.objects.filter(user=self.user, product=self.product).exists()
        )

    def test_purchased_product_can_be_reviewed(self):
        OrderItem.objects.create(
            order=self.order, product=self.product, quantity=1, price=self.product.price
        )

        response = self.client.post(
            reverse("add_review", args=[self.product.id]),
            {"rating": 5, "comment": "Excellent product"},
        )

        self.assertRedirects(
            response, reverse("product_detail", args=[self.product.id])
        )

        self.assertTrue(
            Review.objects.filter(
                user=self.user, product=self.product, rating=5
            ).exists()
        )

    def test_invalid_rating_is_rejected(self):
        OrderItem.objects.create(
            order=self.order, product=self.product, quantity=1, price=self.product.price
        )

        self.client.post(
            reverse("add_review", args=[self.product.id]),
            {"rating": 6, "comment": "Invalid rating test"},
        )

        self.assertFalse(Review.objects.filter(user=self.user).exists())

    def test_user_cannot_edit_another_users_review(self):
        review = Review.objects.create(
            user=self.other_user,
            product=self.product,
            rating=4,
            comment="Another users review",
        )

        response = self.client.get(reverse("edit_review", args=[review.id]))

        self.assertEqual(response.status_code, 404)

    def test_user_can_edit_own_review(self):
        review = Review.objects.create(
            user=self.user, product=self.product, rating=3, comment="Original review"
        )

        response = self.client.post(
            reverse("edit_review", args=[review.id]),
            {"rating": 5, "comment": "Updated review"},
        )

        self.assertEqual(response.status_code, 302)

        review.refresh_from_db()
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.comment, "Updated review")


class OrderCancellationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="cancel_user", password="testpassword123"
        )

        self.product = Product.objects.create(
            name="Cancellation Product",
            price=Decimal("500.00"),
            description="Product for cancellation testing",
            stock=8,
        )

        self.order = Order.objects.create(
            user=self.user,
            customer_name="Test Customer",
            email="test@example.com",
            phone="9876543210",
            address="Test Address",
            total_amount=Decimal("1000.00"),
            status="Pending",
        )

        OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2, price=Decimal("500.00")
        )

        self.client.login(username="cancel_user", password="testpassword123")

    def test_cancelling_pending_order_restores_stock(self):
        response = self.client.post(reverse("cancel_order", args=[self.order.id]))

        self.assertEqual(response.status_code, 302)

        self.product.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(self.product.stock, 10)
        self.assertEqual(self.order.status, "Cancelled")

    def test_cannot_cancel_order_twice(self):
        self.client.post(reverse("cancel_order", args=[self.order.id]))

        self.client.post(reverse("cancel_order", args=[self.order.id]))

        self.product.refresh_from_db()

        self.assertEqual(self.product.stock, 10)

    def test_non_pending_order_cannot_be_cancelled(self):
        self.order.status = "Shipped"
        self.order.save()

        response = self.client.post(reverse("cancel_order", args=[self.order.id]))

        self.assertEqual(response.status_code, 302)

        self.product.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(self.product.stock, 8)
        self.assertEqual(self.order.status, "Shipped")

    def test_get_request_does_not_cancel_order(self):
        response = self.client.get(reverse("cancel_order", args=[self.order.id]))

        self.assertEqual(response.status_code, 302)

        self.product.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(self.product.stock, 8)
        self.assertEqual(self.order.status, "Pending")

    def test_remove_from_cart_handles_invalid_session_quantity(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): "invalid"}
        session.save()

        response = self.client.post(reverse("remove_from_cart", args=[self.product.id]))

        self.assertEqual(response.status_code, 302)

        self.assertNotIn(str(self.product.id), self.client.session.get("cart", {}))

    def test_remove_from_cart_does_not_modify_cart_on_get(self):
        session = self.client.session
        session["cart"] = {str(self.product.id): 3}
        session.save()

        self.client.get(reverse("remove_from_cart", args=[self.product.id]))

        self.assertEqual(self.client.session["cart"][str(self.product.id)], 3)
