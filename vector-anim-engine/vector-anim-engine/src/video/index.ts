import { registerRoot } from 'remotion'
import { RemotionRoot } from './Root'

// Remotion renders nothing until the root is registered
registerRoot(RemotionRoot)

export { RemotionRoot }
export default RemotionRoot
