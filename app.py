from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash
from database import init_db
from models import User, Product, ActivityLog
import re


app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['PER_PAGE'] = 10

# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Silakan login untuk mengakses halaman ini'

@app.before_request
def require_login():
    allowed_routes = ['login', 'register', 'static']

    if request.endpoint and request.endpoint not in allowed_routes and not current_user.is_authenticated:
        return redirect(url_for('login'))

@login_manager.user_loader
def load_user(user_id):
    return User.get(int(user_id))

# Initialize database + akun guru
with app.app_context():
    init_db()

    if not User.find_by_username("guru"):
        User.create_user("guru", "guru@gmail.com", "123", "Guru")

def validate_username(username):
    return re.match(r'^[a-zA-Z0-9_]{3,20}$', username) is not None

def validate_email(email):
    return re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email) is not None

def log_activity(user_id, action, details=None):
    ActivityLog.log(user_id, action, details, request.remote_addr)

# Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = 'remember' in request.form
        
        user_data = User.find_by_username(username)
        
        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data['id'], user_data['username'], user_data['email'], 
                       user_data['full_name'], user_data['is_admin'])
            login_user(user, remember=remember)
            log_activity(user.id, 'LOGIN', f'User logged in from {request.remote_addr}')
            flash('Login berhasil! Selamat datang kembali.', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Username atau password salah!', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        full_name = request.form.get('full_name')
        
        errors = []
        
        if not validate_username(username):
            errors.append('Username harus 3-20 karakter (huruf, angka, underscore)')
        
        if not validate_email(email):
            errors.append('Email tidak valid')
        
        if len(password) < 6:
            errors.append('Password minimal 6 karakter')
        
        if password != confirm_password:
            errors.append('Password dan konfirmasi password tidak cocok')
        
        if not full_name:
            errors.append('Nama lengkap harus diisi')
        
        if User.find_by_username(username):
            errors.append('Username sudah digunakan')
        
        if errors:
            for error in errors:
                flash(error, 'danger')
            return render_template('register.html')
        
        user_id = User.create_user(username, email, password, full_name)
        flash('Registrasi berhasil! Silakan login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    log_activity(current_user.id, 'LOGOUT', 'User logged out')
    logout_user()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    # Get statistics
    with app.app_context():
        from database import get_db_connection
        with get_db_connection() as conn:
            # Total products
            total_products = conn.execute('SELECT COUNT(*) as count FROM products WHERE user_id = ?', 
                                         (current_user.id,)).fetchone()['count']
            
            # Recent products
            recent_products = conn.execute(
                'SELECT * FROM products WHERE user_id = ? ORDER BY created_at DESC LIMIT 5',
                (current_user.id,)
            ).fetchall()
            
            # Low stock products
            low_stock = conn.execute(
                'SELECT COUNT(*) as count FROM products WHERE user_id = ? AND stock < 10',
                (current_user.id,)
            ).fetchone()['count']
    
    return render_template('dashboard.html', 
                         total_products=total_products, 
                         recent_products=recent_products,
                         low_stock=low_stock)

@app.route('/products')
@login_required
def products():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    
    if current_user.is_admin:
        products_list, total = Product.get_all(page, app.config['PER_PAGE'], search)
    else:
        products_list, total = Product.get_user_products(current_user.id, page, app.config['PER_PAGE'])
    
    total_pages = (total + app.config['PER_PAGE'] - 1) // app.config['PER_PAGE']
    
    return render_template('products.html', 
                         products=products_list, 
                         current_page=page, 
                         total_pages=total_pages,
                         total=total,
                         search=search)

@app.route('/products/add', methods=['GET', 'POST'])
@login_required
def add_product():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        stock = int(request.form.get('stock'))
        category = request.form.get('category')
        image_url = request.form.get('image_url')
        
        if not all([name, price, stock]):
            flash('Nama, harga, dan stok harus diisi!', 'danger')
            return render_template('add_product.html')
        
        if price <= 0:
            flash('Harga harus lebih dari 0!', 'danger')
            return render_template('add_product.html')
        
        if stock < 0:
            flash('Stok tidak boleh negatif!', 'danger')
            return render_template('add_product.html')
        
        product_id = Product.create(current_user.id, name, description, price, stock, category, image_url)
        log_activity(current_user.id, 'CREATE_PRODUCT', f'Created product: {name}')
        flash('Produk berhasil ditambahkan!', 'success')
        return redirect(url_for('products'))
    
    return render_template('add_product.html')

@app.route('/products/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required
def edit_product(product_id):
    product = Product.get(product_id)
    
    if not product:
        flash('Produk tidak ditemukan!', 'danger')
        return redirect(url_for('products'))
    
    if not current_user.is_admin and product['user_id'] != current_user.id:
        flash('Anda tidak memiliki akses ke produk ini!', 'danger')
        return redirect(url_for('products'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        stock = int(request.form.get('stock'))
        category = request.form.get('category')
        image_url = request.form.get('image_url')
        
        if not all([name, price, stock]):
            flash('Nama, harga, dan stok harus diisi!', 'danger')
            return render_template('edit_product.html', product=product)
        
        Product.update(product_id, name, description, price, stock, category, image_url)
        log_activity(current_user.id, 'EDIT_PRODUCT', f'Edited product: {name}')
        flash('Produk berhasil diupdate!', 'success')
        return redirect(url_for('products'))
    
    return render_template('edit_product.html', product=product)

@app.route('/products/delete/<int:product_id>')
@login_required
def delete_product(product_id):
    product = Product.get(product_id)
    
    if not product:
        flash('Produk tidak ditemukan!', 'danger')
        return redirect(url_for('products'))
    
    if not current_user.is_admin and product['user_id'] != current_user.id:
        flash('Anda tidak memiliki akses untuk menghapus produk ini!', 'danger')
        return redirect(url_for('products'))
    
    product_name = product['name']
    Product.delete(product_id)
    log_activity(current_user.id, 'DELETE_PRODUCT', f'Deleted product: {product_name}')
    flash('Produk berhasil dihapus!', 'success')
    return redirect(url_for('products'))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'update_profile':
            full_name = request.form.get('full_name')
            email = request.form.get('email')
            
            if not full_name:
                flash('Nama lengkap harus diisi!', 'danger')
            elif not validate_email(email):
                flash('Email tidak valid!', 'danger')
            else:
                User.update_profile(current_user.id, full_name, email)
                log_activity(current_user.id, 'UPDATE_PROFILE', 'Updated profile information')
                flash('Profil berhasil diupdate!', 'success')
        
        elif action == 'change_password':
            current_password = request.form.get('current_password')
            new_password = request.form.get('new_password')
            confirm_password = request.form.get('confirm_password')
            
            if not current_user.check_password(current_password):
                flash('Password saat ini salah!', 'danger')
            elif len(new_password) < 6:
                flash('Password baru minimal 6 karakter!', 'danger')
            elif new_password != confirm_password:
                flash('Password baru dan konfirmasi tidak cocok!', 'danger')
            else:
                User.change_password(current_user.id, new_password)
                log_activity(current_user.id, 'CHANGE_PASSWORD', 'Changed password')
                flash('Password berhasil diubah!', 'success')
        
        return redirect(url_for('profile'))
    
    return render_template('profile.html', user=current_user)

@app.route('/activity-logs')
@login_required
def activity_logs():
    if not current_user.is_admin:
        flash('Hanya admin yang dapat mengakses halaman ini!', 'danger')
        return redirect(url_for('dashboard'))
    
    from database import get_db_connection
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page
    
    with get_db_connection() as conn:
        logs = conn.execute(
            '''SELECT l.*, u.username, u.full_name 
               FROM activity_logs l 
               JOIN users u ON l.user_id = u.id 
               ORDER BY l.timestamp DESC 
               LIMIT ? OFFSET ?''',
            (per_page, offset)
        ).fetchall()
        
        total = conn.execute('SELECT COUNT(*) as count FROM activity_logs').fetchone()['count']
    
    total_pages = (total + per_page - 1) // per_page
    
    return render_template('activity_logs.html', logs=logs, current_page=page, total_pages=total_pages)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)