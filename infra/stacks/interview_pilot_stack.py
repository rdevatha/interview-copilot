import os

import aws_cdk as cdk
from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    aws_apigatewayv2 as apigwv2,
    aws_bedrockagentcore as agentcore,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_cognito as cognito,
    aws_dynamodb as dynamodb,
    aws_ecr_assets as ecr_assets,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_s3 as s3,
)
from aws_cdk.aws_apigatewayv2_integrations import (
    HttpLambdaIntegration,
)
from constructs import Construct


class InterviewPilotStack(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        env_name: str = "dev",
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # -------------------------------------------------------
        # DynamoDB Tables (with Streams for change data capture)
        # -------------------------------------------------------
        session_prep_table = dynamodb.Table(
            self,
            "SessionPrepTable",
            table_name=f"SESSION-PREP-{env_name}",
            partition_key=dynamodb.Attribute(
                name="PK", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="SK", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
        )
        session_prep_table.add_global_secondary_index(
            index_name="GSI1",
            partition_key=dynamodb.Attribute(
                name="GSI1PK", type=dynamodb.AttributeType.STRING
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        session_history_table = dynamodb.Table(
            self,
            "SessionHistoryTable",
            table_name=f"SESSION-HISTORY-{env_name}",
            partition_key=dynamodb.Attribute(
                name="PK", type=dynamodb.AttributeType.STRING
            ),
            sort_key=dynamodb.Attribute(
                name="SK", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
        )
        session_history_table.add_global_secondary_index(
            index_name="GSI1",
            partition_key=dynamodb.Attribute(
                name="GSI1PK", type=dynamodb.AttributeType.STRING
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        # -------------------------------------------------------
        # S3 Buckets
        # -------------------------------------------------------
        data_bucket = s3.Bucket(
            self,
            "DataBucket",
            bucket_name=f"interview-pilot-data-{env_name}-{self.account}",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )

        vectors_bucket = s3.Bucket(
            self,
            "VectorsBucket",
            bucket_name=f"interview-pilot-vectors-{env_name}-{self.account}",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )

        frontend_bucket = s3.Bucket(
            self,
            "FrontendBucket",
            bucket_name=f"interview-pilot-frontend-{env_name}-{self.account}",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # -------------------------------------------------------
        # Cognito User Pool
        # -------------------------------------------------------
        user_pool = cognito.UserPool(
            self,
            "UserPool",
            user_pool_name=f"interview-pilot-{env_name}",
            # Only admins can create users in Cognito Console / admin APIs.
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(
                min_length=8,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=False,
            ),
            removal_policy=RemovalPolicy.DESTROY,
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
        )

        user_pool_client = user_pool.add_client(
            "AppClient",
            user_pool_client_name=f"interview-pilot-client-{env_name}",
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            generate_secret=False,
        )

        # -------------------------------------------------------
        # Lambda Function (Docker container image — REST API only)
        # -------------------------------------------------------
        project_root = os.path.join(os.path.dirname(__file__), "..", "..")
        agentcore_endpoint_name = f"copilot_{env_name}"
        bedrock_speech_model_id = os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-sonic-v2:0")
        bedrock_text_model_id = os.environ.get("BEDROCK_TEXT_MODEL_ID", "amazon.nova-pro-v1:0")

        api_handler = lambda_.DockerImageFunction(
            self,
            "ApiHandler",
            function_name=f"interview-pilot-api-{env_name}",
            code=lambda_.DockerImageCode.from_image_asset(
                directory=project_root,
                file="Dockerfile",
            ),
            memory_size=1024,
            timeout=Duration.seconds(30),
            architecture=lambda_.Architecture.X86_64,
            tracing=lambda_.Tracing.ACTIVE,  # X-Ray tracing
            environment={
                "ENV": env_name,
                "SESSION_PREP_TABLE": session_prep_table.table_name,
                "SESSION_HISTORY_TABLE": session_history_table.table_name,
                "DATA_BUCKET": data_bucket.bucket_name,
                "VECTORS_BUCKET": vectors_bucket.bucket_name,
                "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
                "COGNITO_CLIENT_ID": user_pool_client.user_pool_client_id,
                # Bedrock — Nova Sonic v2 for speech-to-speech
                "BEDROCK_MODEL_ID": bedrock_speech_model_id,
                # Bedrock text model for generation/evaluation/copilot fallback
                "BEDROCK_TEXT_MODEL_ID": bedrock_text_model_id,
                "BEDROCK_KB_ID": "",
                "BEDROCK_AGENT_ID": "",
                "BEDROCK_AGENT_ALIAS_ID": "TSTALIASID",
                # AgentCore Runtime
                "AGENTCORE_ENDPOINT": agentcore_endpoint_name,
                "AGENTCORE_MEMORY_ENABLED": "true",
                "AGENTCORE_MEMORY_TTL_DAYS": "90",
                # Transcribe Streaming
                "TRANSCRIBE_LANGUAGE_CODE": "en-US",
                "TRANSCRIBE_MEDIA_ENCODING": "pcm",
                "TRANSCRIBE_SAMPLE_RATE": "16000",
                "TRANSCRIBE_ENABLE_SPEAKER_DIARIZATION": "true",
                "TRANSCRIBE_MAX_SPEAKER_LABELS": "2",
                # Observability — OTEL disabled in Lambda (no ADOT collector sidecar)
                "OTEL_ENABLED": "false",
                "OTEL_SERVICE_NAME": "interview-pilot",
                "XRAY_TRACING_ENABLED": "true",
                # Rate limiting
                "RATE_LIMIT_DEFAULT": "60/minute",
                "RATE_LIMIT_AUTH": "10/minute",
                # CloudFront domain (set after first deploy)
                "CLOUDFRONT_DOMAIN": "",
            },
        )

        # -------------------------------------------------------
        # IAM Permissions (Lambda — REST API)
        # -------------------------------------------------------
        session_prep_table.grant_read_write_data(api_handler)
        session_history_table.grant_read_write_data(api_handler)
        data_bucket.grant_read_write(api_handler)
        vectors_bucket.grant_read_write(api_handler)

        # DynamoDB Streams read access
        session_prep_table.grant_stream_read(api_handler)
        session_history_table.grant_stream_read(api_handler)

        # Bedrock foundation model + AgentCore access
        api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    # Foundation model invocation (Nova Sonic v2)
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                    # AgentCore Runtime
                    "bedrock:InvokeAgent",
                    "bedrock:GetAgentMemory",
                    "bedrock:DeleteAgentMemory",
                    "bedrock-agentcore:InvokeAgentRuntime",
                    "bedrock-agentcore:InvokeAgentRuntimeWithWebSocketStream",
                    "bedrock-agentcore:GetAgentRuntime",
                    "bedrock-agentcore:GetAgentRuntimeEndpoint",
                    # Knowledge Base RAG
                    "bedrock:Retrieve",
                    "bedrock:RetrieveAndGenerate",
                ],
                resources=["*"],
            )
        )

        # Amazon Transcribe Streaming access
        api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "transcribe:StartStreamTranscription",
                    "transcribe:StartStreamTranscriptionWebSocket",
                ],
                resources=["*"],
            )
        )

        # Cognito read access (for JWT validation)
        api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:GetUser",
                    "cognito-idp:AdminGetUser",
                ],
                resources=[user_pool.user_pool_arn],
            )
        )

        # X-Ray tracing
        api_handler.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "xray:PutTraceSegments",
                    "xray:PutTelemetryRecords",
                    "xray:GetSamplingRules",
                    "xray:GetSamplingTargets",
                ],
                resources=["*"],
            )
        )

        # -------------------------------------------------------
        # API Gateway — HTTP API (REST endpoints only)
        # -------------------------------------------------------
        http_api = apigwv2.HttpApi(
            self,
            "HttpApi",
            api_name=f"interview-pilot-{env_name}",
            default_integration=HttpLambdaIntegration(
                "LambdaIntegration",
                handler=api_handler,
            ),
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_headers=["*"],
                allow_methods=[apigwv2.CorsHttpMethod.ANY],
                allow_origins=["*"],
            ),
        )

        # -------------------------------------------------------
        # AgentCore Runtime — Container image for WebSocket/AI
        # -------------------------------------------------------
        # Build the AgentCore container image (AgentCore requires arm64)
        agentcore_image = ecr_assets.DockerImageAsset(
            self,
            "AgentCoreImage",
            directory=project_root,
            file="Dockerfile.agentcore",
            platform=ecr_assets.Platform.LINUX_ARM64,
        )

        # IAM Role for AgentCore Runtime container
        agentcore_role = iam.Role(
            self,
            "AgentCoreRole",
            role_name=f"interview-pilot-agentcore-{env_name}",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
        )

        # AgentCore needs the same data access as Lambda
        session_prep_table.grant_read_write_data(agentcore_role)
        session_history_table.grant_read_write_data(agentcore_role)
        data_bucket.grant_read_write(agentcore_role)
        vectors_bucket.grant_read_write(agentcore_role)

        # DynamoDB Streams
        session_prep_table.grant_stream_read(agentcore_role)
        session_history_table.grant_stream_read(agentcore_role)

        # Bedrock (foundation model, agents, KB)
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                    "bedrock:InvokeAgent",
                    "bedrock:GetAgentMemory",
                    "bedrock:DeleteAgentMemory",
                    "bedrock:Retrieve",
                    "bedrock:RetrieveAndGenerate",
                ],
                resources=["*"],
            )
        )

        # Amazon Transcribe Streaming
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "transcribe:StartStreamTranscription",
                    "transcribe:StartStreamTranscriptionWebSocket",
                ],
                resources=["*"],
            )
        )

        # Cognito (JWT validation)
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:GetUser",
                    "cognito-idp:AdminGetUser",
                ],
                resources=[user_pool.user_pool_arn],
            )
        )

        # ECR pull (for container image)
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "ecr:GetDownloadUrlForLayer",
                    "ecr:BatchGetImage",
                    "ecr:GetAuthorizationToken",
                ],
                resources=["*"],
            )
        )

        # X-Ray tracing
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "xray:PutTraceSegments",
                    "xray:PutTelemetryRecords",
                    "xray:GetSamplingRules",
                    "xray:GetSamplingTargets",
                ],
                resources=["*"],
            )
        )

        # CloudWatch Logs
        agentcore_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=["*"],
            )
        )

        # -------------------------------------------------------
        # AgentCore Runtime (AWS::BedrockAgentCore::Runtime)
        #
        # Fully managed serverless runtime that hosts our container
        # with native WebSocket + HTTP support. No ALB/VPC needed.
        # -------------------------------------------------------

        # Ensure the role's inline policy (with ECR permissions) is fully
        # created before the Runtime tries to validate the container URI.
        agentcore_role_policy = agentcore_role.node.try_find_child("DefaultPolicy")

        copilot_runtime = agentcore.CfnRuntime(
            self,
            "CopilotRuntime",
            agent_runtime_name=f"interviewpilot_copilot_{env_name}",
            role_arn=agentcore_role.role_arn,
            agent_runtime_artifact=agentcore.CfnRuntime.AgentRuntimeArtifactProperty(
                container_configuration=agentcore.CfnRuntime.ContainerConfigurationProperty(
                    container_uri=agentcore_image.image_uri,
                ),
            ),
            network_configuration=agentcore.CfnRuntime.NetworkConfigurationProperty(
                network_mode="PUBLIC",
            ),
            protocol_configuration="HTTP",
            description="Interview Pilot copilot — real-time WebSocket AI assistant",
            environment_variables={
                "ENV": env_name,
                "SESSION_PREP_TABLE": session_prep_table.table_name,
                "SESSION_HISTORY_TABLE": session_history_table.table_name,
                "DATA_BUCKET": data_bucket.bucket_name,
                "VECTORS_BUCKET": vectors_bucket.bucket_name,
                "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
                "COGNITO_CLIENT_ID": user_pool_client.user_pool_client_id,
                "BEDROCK_MODEL_ID": bedrock_speech_model_id,
                "BEDROCK_TEXT_MODEL_ID": bedrock_text_model_id,
                "AGENTCORE_MEMORY_ENABLED": "true",
                "AGENTCORE_MEMORY_TTL_DAYS": "90",
                "TRANSCRIBE_LANGUAGE_CODE": "en-US",
                "TRANSCRIBE_MEDIA_ENCODING": "pcm",
                "TRANSCRIBE_SAMPLE_RATE": "16000",
                "TRANSCRIBE_ENABLE_SPEAKER_DIARIZATION": "true",
                "TRANSCRIBE_MAX_SPEAKER_LABELS": "2",
                "OTEL_ENABLED": "true",
                "OTEL_SERVICE_NAME": "interview-pilot-agentcore",
                "XRAY_TRACING_ENABLED": "true",
            },
        )

        # Ensure IAM policy is created before Runtime validates ECR access
        if agentcore_role_policy:
            copilot_runtime.node.add_dependency(agentcore_role_policy)

        # RuntimeEndpoint — creates a routable HTTPS endpoint for the runtime
        copilot_endpoint = agentcore.CfnRuntimeEndpoint(
            self,
            "CopilotRuntimeEndpoint",
            agent_runtime_id=copilot_runtime.attr_agent_runtime_id,
            # Keep endpoint pinned to latest runtime version produced by this stack.
            agent_runtime_version=copilot_runtime.attr_agent_runtime_version,
            name=agentcore_endpoint_name,
            description=f"AgentCore Runtime endpoint for {env_name}",
        )

        # -------------------------------------------------------
        # CloudFront Distribution (unified entry point)
        #
        # /api/* → API Gateway HTTP API (REST)
        # WebSocket → Direct pre-signed URL to AgentCore Runtime
        #             (no CloudFront proxy needed)
        # -------------------------------------------------------

        # Origin: API Gateway HTTP API
        # Extract the API GW domain from the URL (https://<id>.execute-api.<region>.amazonaws.com/)
        api_gw_domain = cdk.Fn.select(
            2, cdk.Fn.split("/", http_api.url or "")
        )

        api_gw_origin = origins.HttpOrigin(
            domain_name=api_gw_domain,
            protocol_policy=cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
        )

        # S3 Origin with Origin Access Control (OAC) for the frontend SPA
        frontend_oac = cloudfront.S3OriginAccessControl(
            self,
            "FrontendOAC",
            description=f"OAC for Interview Pilot frontend ({env_name})",
        )

        frontend_origin = origins.S3BucketOrigin.with_origin_access_control(
            frontend_bucket,
            origin_access_control=frontend_oac,
        )

        distribution = cloudfront.Distribution(
            self,
            "Distribution",
            comment=f"Interview Pilot ({env_name})",
            default_root_object="index.html",
            # Default behavior → S3 frontend (SPA)
            default_behavior=cloudfront.BehaviorOptions(
                origin=frontend_origin,
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
            ),
            additional_behaviors={
                # /api/* → API Gateway HTTP API
                "/api/*": cloudfront.BehaviorOptions(
                    origin=api_gw_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                ),
            },
            # SPA routing: return index.html for 403/404 (client-side routing)
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=403,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=Duration.seconds(0),
                ),
                cloudfront.ErrorResponse(
                    http_status=404,
                    response_http_status=200,
                    response_page_path="/index.html",
                    ttl=Duration.seconds(0),
                ),
            ],
        )

        # Inject CloudFront domain into Lambda env (distribution created after Lambda)
        api_handler.add_environment("CLOUDFRONT_DOMAIN", distribution.domain_name)

        # Inject AgentCore Runtime ARN so Lambda can generate pre-signed WS URLs
        api_handler.add_environment("AGENTCORE_RUNTIME_ARN", copilot_runtime.attr_agent_runtime_arn)

        # -------------------------------------------------------
        # Outputs
        # -------------------------------------------------------
        CfnOutput(self, "HttpApiUrl", value=http_api.url or "", description="HTTP API Gateway URL")
        CfnOutput(self, "CloudFrontDomain", value=distribution.domain_name, description="CloudFront distribution domain")
        CfnOutput(self, "CloudFrontUrl", value=f"https://{distribution.domain_name}", description="CloudFront URL")
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=user_pool_client.user_pool_client_id)
        CfnOutput(
            self, "SessionPrepTableName", value=session_prep_table.table_name
        )
        CfnOutput(
            self, "SessionHistoryTableName", value=session_history_table.table_name
        )
        CfnOutput(self, "DataBucketName", value=data_bucket.bucket_name)
        CfnOutput(self, "VectorsBucketName", value=vectors_bucket.bucket_name)
        CfnOutput(self, "FrontendBucketName", value=frontend_bucket.bucket_name, description="S3 bucket for frontend SPA assets")
        CfnOutput(self, "CloudFrontDistributionId", value=distribution.distribution_id, description="CloudFront distribution ID for cache invalidation")
        CfnOutput(self, "AgentCoreImageUri", value=agentcore_image.image_uri, description="AgentCore container image URI")
        CfnOutput(
            self,
            "AgentCoreRuntimeId",
            value=copilot_runtime.attr_agent_runtime_id,
            description="AgentCore Runtime ID",
        )
        CfnOutput(
            self,
            "AgentCoreEndpointId",
            value=copilot_endpoint.attr_id,
            description="AgentCore Runtime Endpoint ID",
        )
