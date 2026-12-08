"""统一响应格式：成功和失败都返回同样的 JSON 结构，前端只判断 code。"""

from flask import jsonify


def success(data=None, message="操作成功", code=200):
    return jsonify({
        "code": code,
        "message": message,
        "data": data,
    }), code


def error(message="操作失败", code=400, data=None):
    return jsonify({
        "code": code,
        "message": message,
        "data": data,
    }), code
