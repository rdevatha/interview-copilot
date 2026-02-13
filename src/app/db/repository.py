from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.common.exceptions import ConflictError, NotFoundError
from app.common.pagination import decode_cursor, encode_cursor


class Repository:
    def __init__(self, dynamodb_resource):
        self._dynamodb = dynamodb_resource

    def _table(self, table_name: str):
        return self._dynamodb.Table(table_name)

    def put(
        self,
        table_name: str,
        item: dict[str, Any],
        condition: str | None = "attribute_not_exists(PK)",
    ) -> None:
        kwargs: dict[str, Any] = {"Item": item}
        if condition:
            kwargs["ConditionExpression"] = condition
        try:
            self._table(table_name).put_item(**kwargs)
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError("Item already exists")
            raise

    def get(self, table_name: str, pk: str, sk: str) -> dict[str, Any] | None:
        response = self._table(table_name).get_item(Key={"PK": pk, "SK": sk})
        return response.get("Item")

    def get_or_raise(self, table_name: str, pk: str, sk: str, resource: str = "Resource") -> dict[str, Any]:
        item = self.get(table_name, pk, sk)
        if item is None:
            raise NotFoundError(resource)
        return item

    def query(
        self,
        table_name: str,
        pk: str,
        sk_prefix: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
        scan_forward: bool = True,
    ) -> tuple[list[dict[str, Any]], str | None]:
        key_condition = Key("PK").eq(pk)
        if sk_prefix:
            key_condition = key_condition & Key("SK").begins_with(sk_prefix)

        kwargs: dict[str, Any] = {
            "KeyConditionExpression": key_condition,
            "Limit": limit,
            "ScanIndexForward": scan_forward,
        }
        if cursor:
            kwargs["ExclusiveStartKey"] = decode_cursor(cursor)

        response = self._table(table_name).query(**kwargs)
        items = response.get("Items", [])
        next_cursor = None
        if "LastEvaluatedKey" in response:
            next_cursor = encode_cursor(response["LastEvaluatedKey"])
        return items, next_cursor

    def query_gsi(
        self,
        table_name: str,
        index_name: str,
        pk: str,
        sk_prefix: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        key_condition = Key("GSI1PK").eq(pk)
        if sk_prefix:
            key_condition = key_condition & Key("GSI1SK").begins_with(sk_prefix)

        kwargs: dict[str, Any] = {
            "IndexName": index_name,
            "KeyConditionExpression": key_condition,
            "Limit": limit,
        }
        if cursor:
            kwargs["ExclusiveStartKey"] = decode_cursor(cursor)

        response = self._table(table_name).query(**kwargs)
        items = response.get("Items", [])
        next_cursor = None
        if "LastEvaluatedKey" in response:
            next_cursor = encode_cursor(response["LastEvaluatedKey"])
        return items, next_cursor

    def update(
        self,
        table_name: str,
        pk: str,
        sk: str,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        if not updates:
            return self.get_or_raise(table_name, pk, sk)

        expr_parts = []
        expr_names = {}
        expr_values = {}
        for i, (key, value) in enumerate(updates.items()):
            attr_name = f"#attr{i}"
            attr_value = f":val{i}"
            expr_parts.append(f"{attr_name} = {attr_value}")
            expr_names[attr_name] = key
            expr_values[attr_value] = value

        response = self._table(table_name).update_item(
            Key={"PK": pk, "SK": sk},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
            ReturnValues="ALL_NEW",
            ConditionExpression="attribute_exists(PK)",
        )
        return response["Attributes"]

    def delete(self, table_name: str, pk: str, sk: str) -> None:
        self._table(table_name).delete_item(Key={"PK": pk, "SK": sk})
