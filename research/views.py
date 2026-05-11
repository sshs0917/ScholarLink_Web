from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Profile, Folder, Tag, Document
import requests
from django.http import JsonResponse, HttpResponse, StreamingHttpResponse, FileResponse
from django.views.decorators.http import require_POST
from pathlib import Path


def index(request):
    # 官网引导页（首页）
    return render(request, 'index.html')

# 登录逻辑
# 删除被遮盖的重复函数声明，保留唯一有效的 login_view
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user is not None:
            auth_login(request, user)
            return redirect('workspace')  # 登录成功跳转到工作台
        else:
            return render(request, 'login.html', {'error': '用户名或密码错误'})
    return render(request, 'login.html')
    # 登录/注册页
    return render(request, 'login.html')

@login_required(login_url='/login/') # 如果没登录，自动跳转到登录页
def workspace(request):
    # 科研工作台（含核心引擎和协作论文编辑器）
    return render(request, 'workspace.html')

@login_required(login_url='/login/')
def dashboard(request):
    # 数据看板页
    return render(request, 'dashboard.html')


# 注册逻辑
def register_view(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        e = request.POST.get('email')
        p = request.POST.get('password')
        cp = request.POST.get('confirm_password')

        if p != cp:
            return render(request, 'register.html', {'error': '两次密码输入不一致'})
        if User.objects.filter(username=u).exists():
            return render(request, 'register.html', {'error': '用户名已存在'})

        # 创建用户
        User.objects.create_user(username=u, email=e, password=p)
        return redirect('login')
    return render(request, 'register.html')


# 登录逻辑
def login_view(request):
    if request.method == 'POST':
        u = request.POST.get('username')
        p = request.POST.get('password')
        user = authenticate(request, username=u, password=p)
        if user is not None:
            auth_login(request, user)
            return redirect('workspace')  # 登录成功跳转到工作台
        else:
            return render(request, 'login.html', {'error': '用户名或密码错误'})
    return render(request, 'login.html')


# 退出逻辑
def logout_view(request):
    auth_logout(request)
    return redirect('index')


@login_required
def profile_view(request):
    # 获取或创建当前用户的 Profile
    profile, created = Profile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        nickname = request.POST.get('nickname')
        avatar = request.FILES.get('avatar')

        if nickname:
            profile.nickname = nickname
        if avatar:
            profile.avatar = avatar

        profile.save()
        return redirect('profile')

    return render(request, 'profile.html', {'profile': profile})

@login_required(login_url='/login/')
def library(request):
    current_folder_id = request.GET.get('folder')
    tag_filter = request.GET.get('tag')
    status_filter = request.GET.get('status')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_folder':
            name = request.POST.get('name')
            parent_id = request.POST.get('parent')
            parent = None
            if parent_id:
                parent = Folder.objects.filter(id=parent_id, owner=request.user).first()
            if name:
                Folder.objects.create(owner=request.user, name=name, parent=parent)
            return redirect('library')
        if action == 'create_tag':
            name = request.POST.get('name')
            if name:
                Tag.objects.get_or_create(owner=request.user, name=name)
            return redirect('library')
        if action == 'create_document':
            title = request.POST.get('title')
            folder_id = request.POST.get('folder')
            tags_text = request.POST.get('tags')
            file = request.FILES.get('file')
            authors = request.POST.get('authors', '')
            year = request.POST.get('year', '')
            journal = request.POST.get('journal', '')
            volume = request.POST.get('volume', '')
            number = request.POST.get('number', '')
            pages = request.POST.get('pages', '')
            doi = request.POST.get('doi', '')
            pdf_url = request.POST.get('pdf_url', '')
            folder = None
            if folder_id:
                folder = Folder.objects.filter(id=folder_id, owner=request.user).first()
            
            # 改进：如果标题为空但有文件，取文件名作为标题
            if not title and file:
                title = file.name
                
            # 后端查重校验：防止表单重复提交相同的 DOI
            if doi:
                existing_doc = Document.objects.filter(owner=request.user, doi=doi).first()
                if existing_doc:
                    from django.contrib import messages
                    messages.warning(request, f"添加失败：文献《{existing_doc.title}》已存在于文献库中。")
                    return redirect('library')
            
            if title:
                # 安全性增强：对超长字符串进行截断，防止数据库 Data too long 报错
                title = title[:500]
                authors = authors[:1000]
                journal = journal[:500]
                doi = doi[:100]
                pdf_url = pdf_url[:500] if pdf_url else ''
                
                doc = Document.objects.create(
                    owner=request.user,
                    title=title,
                    folder=folder,
                    file=file if file else None,
                    status='unread',
                    authors=authors,
                    year=year,
                    journal=journal,
                    volume=volume,
                    number=number,
                    pages=pages,
                    doi=doi,
                    url=pdf_url,
                )
                if tags_text:
                    for raw in tags_text.split(','):
                        name = raw.strip()
                        if not name:
                            continue
                        tag, _ = Tag.objects.get_or_create(owner=request.user, name=name)
                        doc.tags.add(tag)
                from django.contrib import messages
                messages.success(request, f"文献《{title}》上传成功！")
            else:
                from django.contrib import messages
                messages.error(request, "上传失败：请填写文献标题或选择要上传的文件。")
            return redirect('library')
        if action == 'toggle_status':
            doc_id = request.POST.get('doc_id')
            next_status = request.POST.get('next_status')
            doc = Document.objects.filter(id=doc_id, owner=request.user).first()
            if doc and next_status in ['unread', 'read', 'focus']:
                doc.status = next_status
                doc.save()
            return redirect('library')
        if action == 'delete_tag':
            tag_id = request.POST.get('tag_id')
            Tag.objects.filter(id=tag_id, owner=request.user).delete()
            return redirect('library')
        if action == 'delete_folder':
            folder_id = request.POST.get('folder_id')
            Folder.objects.filter(id=folder_id, owner=request.user).delete()
            return redirect('library')
        if action == 'delete_document':
            doc_id = request.POST.get('doc_id')
            doc = Document.objects.filter(id=doc_id, owner=request.user).first()
            if doc:
                if doc.file:
                    doc.file.delete(save=False)
                doc.delete()
            return redirect('library')
        if action == 'upload_file':
            doc_id = request.POST.get('doc_id')
            file = request.FILES.get('file')
            doc = Document.objects.filter(id=doc_id, owner=request.user).first()
            if doc and file:
                doc.file = file
                doc.save()
                from django.contrib import messages
                messages.success(request, f"文献《{doc.title}》文件补传成功！")
            return redirect('library')
        if action == 'bulk_delete_documents':
            ids = request.POST.get('doc_ids', '')
            id_list = [i.strip() for i in ids.split(',') if i.strip().isdigit()]
            for doc_id in id_list:
                doc = Document.objects.filter(id=doc_id, owner=request.user).first()
                if doc:
                    if doc.file:
                        doc.file.delete(save=False)
                    doc.delete()
            return redirect('library')

    folders = Folder.objects.filter(owner=request.user).order_by('name')
    documents = Document.objects.filter(owner=request.user).order_by('-created_at')
    if current_folder_id:
        documents = documents.filter(folder_id=current_folder_id)
    if tag_filter:
        documents = documents.filter(tags__name=tag_filter, tags__owner=request.user)
    if status_filter in ['unread', 'read', 'focus']:
        documents = documents.filter(status=status_filter)

    tags = Tag.objects.filter(owner=request.user).order_by('name')
    return render(request, 'library.html', {
        'folders': folders,
        'documents': documents,
        'tags': tags,
        'current_folder_id': current_folder_id,
        'tag_filter': tag_filter,
        'status_filter': status_filter,
    })

@login_required(login_url='/login/')
def document_read(request, doc_id):
    doc = Document.objects.filter(id=doc_id, owner=request.user).first()
    if not doc or (not doc.file and not doc.url):
        return redirect('library')
    return render(request, 'document_read.html', {'doc': doc})

@login_required(login_url='/login/')
def document_preview(request, doc_id):
    doc = Document.objects.filter(id=doc_id, owner=request.user).first()
    if not doc or not doc.file:
        return redirect('library')
    return FileResponse(doc.file.open('rb'), content_type='application/pdf')

@login_required(login_url='/login/')
def library_bib(request):
    if request.method == 'POST':
        ids = request.POST.get('doc_ids', '')
        id_list = [i.strip() for i in ids.split(',') if i.strip().isdigit()]
        docs = Document.objects.filter(owner=request.user, id__in=id_list).order_by('-created_at')
    else:
        docs = Document.objects.filter(owner=request.user).order_by('-created_at')
    entries = []
    for doc in docs:
        entry_type = 'article' if doc.journal or doc.volume or doc.number or doc.pages else 'misc'
        key = f"doc{doc.id}"
        fields = []
        if doc.authors:
            fields.append(f"  author = {{{doc.authors}}}")
        if doc.title:
            fields.append(f"  title = {{{doc.title}}}")
        if doc.journal:
            fields.append(f"  journal = {{{doc.journal}}}")
        if doc.year:
            fields.append(f"  year = {{{doc.year}}}")
        if doc.volume:
            fields.append(f"  volume = {{{doc.volume}}}")
        if doc.number:
            fields.append(f"  number = {{{doc.number}}}")
        if doc.pages:
            fields.append(f"  pages = {{{doc.pages}}}")
        if doc.doi:
            fields.append(f"  doi = {{{doc.doi}}}")
        if doc.file:
            url = request.build_absolute_uri(doc.file.url)
            fields.append(f"  url = {{{url}}}")
        elif doc.url:
            fields.append(f"  url = {{{doc.url}}}")
        entry = f"@{entry_type}{{{key},\n" + ",\n".join(fields) + "\n}"
        entries.append(entry)
    content = "\n\n".join(entries)
    resp = HttpResponse(content, content_type='text/plain; charset=utf-8')
    resp['Content-Disposition'] = 'attachment; filename=\"references.bib\"'
    return resp

@login_required(login_url='/login/')
def export_latex(request):
    if request.method != 'POST':
        return redirect('workspace')
    latex_content = request.POST.get('latex_content', '')
    docs = Document.objects.filter(owner=request.user).order_by('-created_at')
    entries = []
    for doc in docs:
        entry_type = 'article' if doc.journal or doc.volume or doc.number or doc.pages else 'misc'
        key = f"doc{doc.id}"
        fields = []
        if doc.authors:
            fields.append(f"  author = {{{doc.authors}}}")
        if doc.title:
            fields.append(f"  title = {{{doc.title}}}")
        if doc.journal:
            fields.append(f"  journal = {{{doc.journal}}}")
        if doc.year:
            fields.append(f"  year = {{{doc.year}}}")
        if doc.volume:
            fields.append(f"  volume = {{{doc.volume}}}")
        if doc.number:
            fields.append(f"  number = {{{doc.number}}}")
        if doc.pages:
            fields.append(f"  pages = {{{doc.pages}}}")
        if doc.doi:
            fields.append(f"  doi = {{{doc.doi}}}")
        if doc.file:
            url = request.build_absolute_uri(doc.file.url)
            fields.append(f"  url = {{{url}}}")
        elif doc.url:
            fields.append(f"  url = {{{doc.url}}}")
        entry = f"@{entry_type}{{{key},\n" + ",\n".join(fields) + "\n}"
        entries.append(entry)
    bib_content = "\n\n".join(entries)
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('main.tex', latex_content)
        zf.writestr('references.bib', bib_content)
    resp = HttpResponse(buf.getvalue(), content_type='application/zip')
    resp['Content-Disposition'] = 'attachment; filename=\"paper_tex.zip\"'
    return resp

@login_required
@require_POST
def fetch_doi_info(request):
    doi = request.POST.get('doi', '').strip()
    if not doi:
        return JsonResponse({'status': 'error', 'msg': '请输入DOI'})
        
    # 1. 查重逻辑：检查当前用户的文献库中是否已存在该 DOI
    existing_doc = Document.objects.filter(owner=request.user, doi=doi).first()
    if existing_doc:
        return JsonResponse({'status': 'error', 'msg': f'文献已存在于您的文献库中：\n《{existing_doc.title}》\n请勿重复添加。'})

    # SakuraCat 代理配置
    proxies = {
        'http': 'http://127.0.0.1:7890',
        'https': 'http://127.0.0.1:7890',
    }

    headers = {
        "User-Agent": "ScholarLink/1.0 (mailto:scholarlink@example.com)",
        "Accept": "application/json"
    }

    try:
        url = f"https://api.crossref.org/works/{doi}"
        response = None
        try:
            # 1. 尝试使用代理抓取 DOI
            response = requests.get(url, headers=headers, proxies=proxies, timeout=10)
        except:
            # 2. 如果代理失败，尝试直连
            try:
                response = requests.get(url, headers=headers, timeout=10)
            except Exception as e:
                return JsonResponse({'status': 'error', 'msg': f'网络连接失败。请检查网络或代理设置。详情: {str(e)}'})

        if not response or response.status_code != 200:
            return JsonResponse({'status': 'error', 'msg': 'DOI不存在或无法查询（源站返回错误）'})

        data = response.json()
        item = data.get('message', {})

        title = item.get('title', [None])[0] or ''
        authors = []
        for a in item.get('author', []):
            authors.append(f"{a.get('family','')}, {a.get('given','')}")
        authors_str = '; '.join(authors)

        year = ''
        pub = item.get('published-print') or item.get('published-online')
        if pub and pub.get('date-parts'):
            year = str(pub['date-parts'][0][0])

        journal = item.get('container-title', [None])[0] or ''
        volume = item.get('volume', '')
        number = item.get('issue', '')
        pages = item.get('page', '')
        
        # 尝试获取 PDF 链接
        pdf_url = ''
        # 1. 从 Crossref 的 link 字段找
        links = item.get('link', [])
        for l in links:
            if l.get('content-type') == 'application/pdf':
                pdf_url = l.get('URL', '')
                break
        
        # 2. 如果 Crossref 没给，尝试使用 Unpaywall API
        if not pdf_url:
            try:
                up_url = f"https://api.unpaywall.org/v2/{doi}?email=scholarlink@example.com"
                # 同样尝试代理和直连
                try:
                    up_res = requests.get(up_url, timeout=5, proxies=proxies)
                except:
                    up_res = requests.get(up_url, timeout=5)
                    
                if up_res.status_code == 200:
                    up_data = up_res.json()
                    pdf_url = up_data.get('best_oa_location', {}).get('url_for_pdf', '')
            except:
                pass

        return JsonResponse({
            'status': 'success',
            'data': {
                'title': title, 'authors': authors_str, 'year': year,
                'journal': journal, 'volume': volume, 'number': number, 'pages': pages,
                'pdf_url': pdf_url
            }
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'msg': f'处理抓取结果时发生错误：{str(e)}'})
