import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Project, Experiment, ExperimentData,JoinRequest
from django.contrib.auth.models import User
from django.contrib import messages
import re
import requests
import io
from django.http import JsonResponse
from django.contrib.auth.decorators import user_passes_test
import base64
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt





@user_passes_test(lambda u: u.is_superuser)
def workflow_mgmt_view(request):

    external_url = "http://localhost:8080/admin/application/workspace/019afd25-2bd0-7cd2-9d05-c2691f6ee7e0/workflow"
    return render(request, 'admin/workflow_embed.html', {'external_url': external_url})


@login_required
def project_list(request):
    # 处理创建或加入课题组的请求
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create':
            name = request.POST.get('name')
            desc = request.POST.get('description', '')
            if name:
                new_project = Project.objects.create(name=name, description=desc, creator=request.user)
                new_project.members.add(request.user)  # 将创建者自动加入该组

        elif action == 'join':
            project_id = request.POST.get('project_id')
            try:
                # 获取课题组对象
                project = Project.objects.get(id=project_id)
                # 1. 检查是否已经是成员
                if request.user in project.members.all():
                    messages.info(request, f"您已经是 {project.name} 的成员了，无需重复申请。")
                else:
                    # 2. 尝试获取或创建申请记录
                    obj, created = JoinRequest.objects.get_or_create(
                        user=request.user,
                        project=project,
                        status='pending'

                    )
                    if created:
                        messages.success(request, f"已向 {project.name} 发送加入申请，请等待组长审批。")
                    else:
                        # 如果 created 为 False，说明数据库里已经有这条 pending 记录了
                        messages.warning(request, "您已提交过申请，请勿重复操作，耐心等待审批。")
            except (Project.DoesNotExist, ValueError):
                # 捕获 ID 不存在或输入了非数字字符的情况
                messages.error(request, "课题组不存在，请核对 ID 是否正确。")
            return redirect('project_list')

    # 获取当前用户所在的所有课题组
    projects = request.user.projects.all().order_by('-created_at')
    pending_requests = JoinRequest.objects.filter(user=request.user, status='pending').order_by('-created_at')
    return render(request, 'project_list.html', {
        'projects': projects,
        'pending_requests': pending_requests  # 传给前端
    })


@login_required
def project_detail(request, project_id):
    # 确保只能访问自己所在的课题组
    project = get_object_or_404(Project, id=project_id, members=request.user)

    # 处理新建实验的请求
    if request.method == 'POST':
        exp_name = request.POST.get('name')
        if exp_name:
            Experiment.objects.create(
                project=project,
                name=exp_name,
                created_by=request.user
            )
        return redirect('project_detail', project_id=project.id)

    experiments = project.experiments.all().order_by('-created_at')
    return render(request, 'project_detail.html', {
        'project': project,
        'experiments': experiments
    })


@login_required
def experiment_detail(request, exp_id):
    experiment = get_object_or_404(Experiment, id=exp_id)

    # 动作：更新实验的列名定义（初始化和后续修改都走这里）
    if request.method == 'POST' and request.user == experiment.created_by:
        action = request.POST.get('action')

        if action == 'update_schema':
            # 接收前端传来的列名列表（排除空值）
            param_keys = [k.strip() for k in request.POST.getlist('param_keys') if k.strip()]
            metric_keys = [k.strip() for k in request.POST.getlist('metric_keys') if k.strip()]

            if param_keys or metric_keys:
                experiment.parameter_keys = param_keys
                experiment.metric_keys = metric_keys
                experiment.save()
                messages.success(request, "实验模板字段已成功更新！")
            else:
                messages.error(request, "至少需要保留一个参数或指标列。")
            return redirect('experiment_detail', exp_id=experiment.id)

    records = experiment.data_records.all().order_by('-created_at')
    return render(request, 'experiment_detail.html', {
        'experiment': experiment,
        'records': records
    })


@login_required
def upload_data(request, exp_id):
    if request.method == 'POST':
        experiment = get_object_or_404(Experiment, id=exp_id)


        params_dict = {}
        for key in experiment.parameter_keys:
            # 假设前端 input 的 name 是 "param_批大小"
            params_dict[key] = request.POST.get(f'param_{key}', '')

        metrics_dict = {}
        for key in experiment.metric_keys:
            metrics_dict[key] = request.POST.get(f'metric_{key}', '')

        ExperimentData.objects.create(
            experiment=experiment,
            uploaded_by=request.user,
            parameters=params_dict,
            metrics=metrics_dict
        )
        messages.success(request, "数据上传成功！")

    return redirect('experiment_detail', exp_id=exp_id)


@login_required
def manage_project(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    if request.method == 'POST':
        action = request.POST.get('action')

        # 动作 1：解散课题组 (只有创建者能操作)
        if action == 'delete_project' and request.user == project.creator:
            project.delete()
            return redirect('project_list')  # 解散后回到大厅

        # 动作 2：踢出成员 (只有创建者能操作)
        elif action == 'remove_member' and request.user == project.creator:
            user_id = request.POST.get('user_id')
            user_to_remove = get_object_or_404(User, id=user_id)
            if user_to_remove != project.creator:  # 不能把自己踢了
                project.members.remove(user_to_remove)

        # 动作 3：退出课题组 (普通成员操作)
        elif action == 'quit_project' and request.user in project.members.all():
            if request.user != project.creator:  # 创建者不能直接退出，只能解散
                project.members.remove(request.user)
                return redirect('project_list')  # 退出后回到大厅

    # 操作完踢人后，刷新留在当前详情页
    return redirect('project_detail', project_id=project.id)


@login_required
def handle_join_request(request, req_id):
    join_req = get_object_or_404(JoinRequest, id=req_id)
    # 鉴权：只有课题组创建者（组长）有权审批
    if request.user != join_req.project.creator:
        return redirect('project_list')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'approve':
            join_req.status = 'approved'
            join_req.project.members.add(join_req.user)  # 正式加入
        elif action == 'reject':
            join_req.status = 'rejected'
        join_req.save()

    return redirect('project_detail', project_id=join_req.project.id)


@login_required
def delete_data(request, record_id):
    # 获取具体的这条实验数据
    record = get_object_or_404(ExperimentData, id=record_id)
    experiment_id = record.experiment.id

    # 鉴权核心：只有【数据上传者本人】或【课题组组长】有权删除
    if request.user == record.uploaded_by or request.user == record.experiment.project.creator:
        if request.method == 'POST':
            record.delete()
            messages.success(request, "该条实验数据已成功删除。")
    else:
        # 防御性编程：防止别人恶意伪造 POST 请求
        messages.error(request, "权限不足：您只能删除自己上传的数据。")

    # 删除完毕后，无缝跳转回当前实验的大盘
    return redirect('experiment_detail', exp_id=experiment_id)


@login_required
def ai_analyze_data(request, exp_id):
    experiment = get_object_or_404(Experiment, id=exp_id)
    records = experiment.data_records.all()

    if not records.exists():
        return JsonResponse({'error': '当前暂无数据，无法生成图表。'}, status=400)

    # 1. 动态提取真实的自变量 (X) 和 因变量 (Y)
    raw_data = []
    x_label = '实验参数'
    y_label = '实验指标'

    # 尝试从第一条数据中获取键名，作为图表的坐标轴标签
    first_record = records.first()

    # 假设前端存入的是字典结构，我们取第一个键值对来作图
    x_key = list(first_record.parameters.keys())[0] if first_record.parameters else None
    y_key = list(first_record.metrics.keys())[0] if first_record.metrics else None

    if x_key: x_label = x_key
    if y_key: y_label = y_key

    for r in records:
        try:
            # 将 JSON 中的字符串数值转化为 float
            x_val = float(r.parameters[x_key]) if x_key and x_key in r.parameters else 0.0
            y_val = float(r.metrics[y_key]) if y_key and y_key in r.metrics else 0.0
            raw_data.append((x_val, y_val))
        except (ValueError, TypeError):
            # 如果某条数据不是数字（比如存了文本），直接跳过，防止画图崩溃
            continue

    # 2. 关键点：按照 X 轴数值大小进行排序
    # 画折线图必须按 X 排序，否则如果上传顺序乱了，折线会左右乱窜
    raw_data.sort(key=lambda item: item[0])

    # 拆分出作图用的 X 列表和 Y 列表
    x_data = [item[0] for item in raw_data]
    y_data = [item[1] for item in raw_data]

    if not x_data:
        return JsonResponse({'error': '数据格式不符合绘图要求（请确保参数和指标包含数值）。'}, status=400)

    # 3. 使用 Matplotlib 绘图
    plt.figure(figsize=(8, 5))
    plt.rcParams['font.sans-serif'] = ['SimHei']  # 支持中文
    plt.rcParams['axes.unicode_minus'] = False

    # 绘制折线图，替换为真正的参数名称
    plt.plot(x_data, y_data, marker='o', linestyle='-', color='#003366',
             linewidth=2, markersize=6, label=f'{y_label}趋势')

    plt.title(f'{experiment.name} 核心变量关系分析', fontsize=14, color='#333', pad=15)
    plt.xlabel(x_label, fontsize=11)
    plt.ylabel(y_label, fontsize=11)

    plt.grid(True, linestyle='--', alpha=0.6)
    plt.legend()
    plt.tight_layout()

    # 4. 转换为 Base64
    buffer = io.BytesIO()
    plt.savefig(buffer, format='png', dpi=100)
    plt.close()

    image_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    buffer.close()

    return JsonResponse({
        'status': 'success',
        'plot_url': f'data:image/png;base64,{image_base64}',
        'analysis_text': f'系统已自动提取参数【{x_label}】与指标【{y_label}】进行建模关联。图表展示了变量间的趋势变化。'
    })



# def format_experiment_prompt(data_id):
#     # 根据你定义的 Django Model 获取数据
#     item = ExperimentData.objects.get(id=data_id)
#
#     # 提取 JSONField 内容
#     params = ", ".join([f"{k}: {v}" for k, v in item.parameters.items()])
#     metrics = ", ".join([f"{k}: {v}" for k, v in item.metrics.items()])
#
#     # 构建纯粹的数据 Prompt
#     prompt = (
#         f"以下是我的实验数据：\n"
#         f"实验设置：{params}\n"
#         f"评价指标：{metrics}\n"
#         f"请根据这些数据生成一段 Echarts 的 Option JSON 配置代码。请只返回 JSON 代码，不要解释。"
#     )
#     return prompt
#
#
# MAXKB_BASE_URL = "http://202.182.125.24:22922"
# MAXKB_API_KEY = "application-98e3cd83b166228b515f21e8a739865d"
#
#
#
# HEADERS = {
#     "Authorization": f"Bearer {MAXKB_API_KEY}"
# }
#
#
# def format_experiment_prompt(experiment_id):
#     """辅助函数：将实验数据格式化为 Prompt"""
#     records = ExperimentData.objects.filter(experiment_id=experiment_id)
#     if not records.exists():
#         return "没有找到实验数据。"
#
#     data_texts = []
#     for item in records:
#         params = ", ".join([f"{k}: {v}" for k, v in item.parameters.items()])
#         metrics = ", ".join([f"{k}: {v}" for k, v in item.metrics.items()])
#         data_texts.append(f"上传者: {item.uploaded_by.username} | 设置: {params} | 指标: {metrics}")
#
#     prompt = (
#             f"以下是我的实验数据：\n" +
#             "\n".join(data_texts) +
#             f"\n请根据这些数据生成一段 Echarts 的 Option JSON 配置代码。请只返回 JSON 代码，不要包含任何解释性文字或 Markdown 标记。"
#     )
#     return prompt
#
#
# def extract_json_from_markdown(text):
#     """
#     剔除 AI 回复中的 Markdown 代码块标记，提取纯 JSON。
#     """
#     backtick = '\x60'
#     # 修复点：正则中的 \{ 和 \} 在 f-string 中必须写成 \{{ 和 \}}
#     pattern = rf'{backtick}{{3}}(?:json)?\s*(\{{.*?\}}|\[.*?\])\s*{backtick}{{3}}'
#
#     match = re.search(pattern, text, re.DOTALL)
#
#     if match:
#         return match.group(1).strip()
#
#     return text.strip()
#
#
# def ai_analyze_data(request, exp_id):
#     if request.method != 'POST':
#         return JsonResponse({"error": "仅支持 POST 请求"})
#
#     # --- 1. 拦截前端发来的异常 ---
#     try:
#         if not request.body:
#             return JsonResponse({"error": "前端发送的请求体为空！"})
#         body = json.loads(request.body)
#     except json.JSONDecodeError:
#         return JsonResponse({"error": f"前端发送的数据不是合法的JSON! 原始数据: {request.body}"})
#
#     step = body.get('step')
#
#     try:
#         # ================= 阶段一：初始化 =================
#         if step == 'init':
#             open_url = f"{MAXKB_BASE_URL}/chat/api/open"
#             open_response = requests.get(open_url, headers=HEADERS)
#
#             try:
#                 open_res_json = open_response.json()
#             except json.JSONDecodeError:
#                 return JsonResponse({
#                     "error": f"MaxKB /open 接口未返回 JSON！状态码: {open_response.status_code}",
#                     "details": open_response.text[:200]
#                 })
#
#             if open_response.status_code != 200:
#                 return JsonResponse({"error": "MaxKB 拒绝了连接", "details": open_res_json})
#
#             chat_id = open_res_json.get("data")
#             prompt = format_experiment_prompt(exp_id)
#             chat_url = f"{MAXKB_BASE_URL}/chat/api/chat_message/{chat_id}"
#             payload = {"message": prompt, "re_chat": False, "stream": False}
#
#             chat_response = requests.post(chat_url, json=payload, headers=HEADERS)
#
#             try:
#                 chat_res = chat_response.json()
#             except json.JSONDecodeError:
#                 return JsonResponse({
#                     "error": f"MaxKB /chat_message 接口崩溃了！状态码: {chat_response.status_code}",
#                     "details": chat_response.text[:200]
#                 })
#
#             # --- 解析 MaxKB 返回的 <form_rander> 标签 ---
#             content = chat_res.get('data', {}).get('content', '')
#             form_match = re.search(r'<form_rander>(.*?)</form_rander>', content, re.DOTALL)
#
#             if form_match:
#                 form_json_str = form_match.group(1)
#                 try:
#                     form_json = json.loads(form_json_str)
#                     return JsonResponse({
#                         "status": "need_form",
#                         "chat_id": chat_id,
#                         "form_json": form_json,
#                         "raw_response": chat_res,
#                         "message": "请选择你要生成的图表样式"
#                     })
#                 except json.JSONDecodeError:
#                     return JsonResponse({"error": "解析表单数据失败"})
#             else:
#                 return JsonResponse({"error": "AI 未按预期返回表单"})
#
#         # ================= 阶段二：提交表单 =================
#         elif step == 'submit_form':
#             chat_id = body.get('chat_id')
#             raw_response = body.get('raw_response')
#             selected_value = body.get('selected_value')
#             selected_text = body.get('selected_text')
#
#             if not chat_id or not raw_response:
#                 return JsonResponse({"error": "缺少关键的上下文数据"})
#
#             try:
#                 # 1. 按照你的思路，精准修改推理内容
#                 if "data" in raw_response and "answer_list" in raw_response["data"]:
#                     raw_response["data"]["answer_list"][0]["reasoning_content"] = f"用户已确认选择：{selected_text}"
#
#                 # 2. 修改表单状态：注入数据并将 is_submit 设为 true
#                 content_str = raw_response["data"]["content"]
#                 form_match = re.search(r'<form_rander>(.*?)</form_rander>', content_str, re.DOTALL)
#
#                 if form_match:
#                     form_json = json.loads(form_match.group(1))
#                     field_name = form_json["form_field_list"][0]["field"]
#                     form_json["form_data"] = {field_name: selected_value}
#                     form_json["is_submit"] = True  # 关键：告诉状态机此节点已完成
#
#                     # 3. 重新拼装成 MaxKB 识别的指令字符串
#                     updated_form_str = f"<form_rander>{json.dumps(form_json, ensure_ascii=False)}</form_rander>"
#
#                     # 4. 构建符合 API 规范的请求体
#                     # 必须将修改后的完整状态作为 message 发送，这样 MaxKB 才能识别到上下文的连续性
#                     payload = {
#                         "message": updated_form_str,
#                         "re_chat": False,
#                         "stream": False
#                     }
#
#                     chat_url = f"{MAXKB_BASE_URL}/chat/api/chat_message/{chat_id}"
#                     chat_response = requests.post(chat_url, json=payload, headers=HEADERS)
#                     chat_res = chat_response.json()
#
#                     # --- 后续处理逻辑（提取 Echarts JSON） ---
#                     if chat_res.get('data') and chat_res['data'].get('content'):
#                         raw_content = chat_res['data']['content']
#                         clean_json_str = extract_json_from_markdown(raw_content)
#                         try:
#                             echarts_option = json.loads(clean_json_str)
#                             return JsonResponse({"status": "success", "option": echarts_option})
#                         except json.JSONDecodeError:
#                             return JsonResponse({"error": "AI 生成代码解析失败", "raw_content": raw_content})
#
#                 return JsonResponse({"error": "表单匹配失败"})
#
#             except Exception as e:
#                 return JsonResponse({"error": f"组装数据失败: {str(e)}"})
#
#
#             chat_url = f"{MAXKB_BASE_URL}/chat/api/chat_message/{chat_id}"
#
#
#             chat_response = requests.post(chat_url, json=raw_response, headers=HEADERS)
#
#             try:
#                 chat_res = chat_response.json()
#             except json.JSONDecodeError:
#                 return JsonResponse({"error": "MaxKB 提交表单时崩溃"})
#
#             if chat_res.get('data') and chat_res['data'].get('content'):
#                 raw_content = chat_res['data']['content']
#                 clean_json_str = extract_json_from_markdown(raw_content)
#
#                 try:
#                     echarts_option = json.loads(clean_json_str)
#                     return JsonResponse({"status": "success", "option": echarts_option})
#                 except json.JSONDecodeError:
#                     return JsonResponse({"error": "AI 生成的代码无法解析为 JSON", "raw_content": raw_content})
#
#             return JsonResponse({"error": "未能获取到图表配置", "details": chat_res})
#
#         # ================= 阶段三：未知步骤兜底 (防止返回 None) =================
#         return JsonResponse({"error": f"前端请求了一个未知的步骤: {step}"})
#
#     except Exception as e:
#         return JsonResponse({"error": f"Django 内部严重错误: {str(e)}"})

