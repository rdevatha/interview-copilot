import { Amplify } from "aws-amplify";

const userPoolId = import.meta.env.VITE_COGNITO_USER_POOL_ID as string;
const userPoolClientId = import.meta.env.VITE_COGNITO_CLIENT_ID as string;
const region = import.meta.env.VITE_COGNITO_REGION as string;

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId,
      userPoolClientId,
      loginWith: {
        email: true,
      },
    },
  },
});

export { Amplify };

/**
 * Re-export region so other modules can reference it without
 * reading env vars directly.
 */
export const cognitoRegion = region;
