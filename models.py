from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection
from datetime import datetime

class User(UserMixin):
    def __init__(self, id, username, email, full_name, is_admin=False):
        self.id = id
        self.username = username
        self.email = email
        self.full_name = full_name
        self.is_admin = is_admin
    
    @staticmethod
    def get(user_id):
        with get_db_connection() as conn:
            user = conn.execute(
                'SELECT id, username, email, full_name, is_admin FROM users WHERE id = ?',
                (user_id,)
            ).fetchone()
            if user:
                return User(user['id'], user['username'], user['email'], 
                           user['full_name'], user['is_admin'])
            return None
    
    @staticmethod
    def find_by_username(username):
        with get_db_connection() as conn:
            user = conn.execute(
                'SELECT * FROM users WHERE username = ?',
                (username,)
            ).fetchone()
            return user
    
    @staticmethod
    def create_user(username, email, password, full_name):
        hashed_password = generate_password_hash(password)
        with get_db_connection() as conn:
            cursor = conn.execute(
                'INSERT INTO users (username, email, password_hash, full_name) VALUES (?, ?, ?, ?)',
                (username, email, hashed_password, full_name)
            )
            conn.commit()
            return cursor.lastrowid
    
    def check_password(self, password):
        with get_db_connection() as conn:
            user = conn.execute(
                'SELECT password_hash FROM users WHERE id = ?',
                (self.id,)
            ).fetchone()
            return check_password_hash(user['password_hash'], password)
    
    @staticmethod
    def update_profile(user_id, full_name, email):
        with get_db_connection() as conn:
            conn.execute(
                'UPDATE users SET full_name = ?, email = ? WHERE id = ?',
                (full_name, email, user_id)
            )
            conn.commit()
    
    @staticmethod
    def change_password(user_id, new_password):
        hashed_password = generate_password_hash(new_password)
        with get_db_connection() as conn:
            conn.execute(
                'UPDATE users SET password_hash = ? WHERE id = ?',
                (hashed_password, user_id)
            )
            conn.commit()

class Product:
    @staticmethod
    def create(user_id, name, description, price, stock, category, image_url=None):
        with get_db_connection() as conn:
            cursor = conn.execute(
                '''INSERT INTO products (user_id, name, description, price, stock, category, image_url)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (user_id, name, description, price, stock, category, image_url)
            )
            conn.commit()
            return cursor.lastrowid
    
    @staticmethod
    def get(product_id):
        with get_db_connection() as conn:
            product = conn.execute(
                'SELECT p.*, u.username FROM products p JOIN users u ON p.user_id = u.id WHERE p.id = ?',
                (product_id,)
            ).fetchone()
            return product
    
    @staticmethod
    def get_all(page=1, per_page=10, search=None):
        offset = (page - 1) * per_page
        with get_db_connection() as conn:
            query = 'SELECT p.*, u.username FROM products p JOIN users u ON p.user_id = u.id'
            params = []
            
            if search:
                query += ' WHERE p.name LIKE ? OR p.description LIKE ? OR p.category LIKE ?'
                search_param = f'%{search}%'
                params = [search_param, search_param, search_param]
            
            query += ' ORDER BY p.created_at DESC LIMIT ? OFFSET ?'
            params.extend([per_page, offset])
            
            products = conn.execute(query, params).fetchall()
            
            # Get total count
            count_query = 'SELECT COUNT(*) as count FROM products'
            if search:
                count_query += ' WHERE name LIKE ? OR description LIKE ? OR category LIKE ?'
                total = conn.execute(count_query, [search_param, search_param, search_param]).fetchone()['count']
            else:
                total = conn.execute(count_query).fetchone()['count']
            
            return products, total
    
    @staticmethod
    def get_user_products(user_id, page=1, per_page=10):
        offset = (page - 1) * per_page
        with get_db_connection() as conn:
            products = conn.execute(
                'SELECT * FROM products WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?',
                (user_id, per_page, offset)
            ).fetchall()
            
            total = conn.execute(
                'SELECT COUNT(*) as count FROM products WHERE user_id = ?',
                (user_id,)
            ).fetchone()['count']
            
            return products, total
    
    @staticmethod
    def update(product_id, name, description, price, stock, category, image_url=None):
        with get_db_connection() as conn:
            conn.execute(
                '''UPDATE products 
                   SET name = ?, description = ?, price = ?, stock = ?, category = ?, 
                       image_url = ?, updated_at = CURRENT_TIMESTAMP 
                   WHERE id = ?''',
                (name, description, price, stock, category, image_url, product_id)
            )
            conn.commit()
    
    @staticmethod
    def delete(product_id):
        with get_db_connection() as conn:
            conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
            conn.commit()
    
    @staticmethod
    def update_stock(product_id, quantity):
        with get_db_connection() as conn:
            conn.execute('UPDATE products SET stock = stock - ? WHERE id = ?', (quantity, product_id))
            conn.commit()

class ActivityLog:
    @staticmethod
    def log(user_id, action, details=None, ip_address=None):
        with get_db_connection() as conn:
            conn.execute(
                'INSERT INTO activity_logs (user_id, action, details, ip_address) VALUES (?, ?, ?, ?)',
                (user_id, action, details, ip_address)
            )
            conn.commit()