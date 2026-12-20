<?php

declare(strict_types=1);

use App\Controller\OsApiController;
use App\Http\OsHttpBridge;
use Symfony\Component\EventDispatcher\EventDispatcher;
use Symfony\Component\HttpFoundation\RequestStack;
use Symfony\Component\HttpKernel\Controller\ArgumentResolver;
use Symfony\Component\HttpKernel\Controller\ControllerResolver;
use Symfony\Component\HttpKernel\Event\RequestEvent;
use Symfony\Component\HttpKernel\HttpKernel;
use Symfony\Component\HttpKernel\KernelEvents;
use Symfony\Component\Routing\Exception\MethodNotAllowedException;
use Symfony\Component\Routing\Exception\ResourceNotFoundException;
use Symfony\Component\Routing\Loader\AttributeClassLoader;
use Symfony\Component\Routing\Matcher\UrlMatcher;
use Symfony\Component\Routing\RequestContext;
use Symfony\Component\Routing\Route;
use Omniscenda\Service\Application;
use Omniscenda\Service\Http;

require __DIR__ . '/vendor/autoload.php';

$label = getenv('OS_OPTICS_STATE');
$label = $label === false ? 'demo' : $label;
if (preg_match('/\A[a-z0-9][a-z0-9-]{0,40}\z/', $label) !== 1) {
    throw new InvalidArgumentException('Invalid local state label.');
}
$state = __DIR__ . '/var/state/' . $label;
foreach ([__DIR__ . '/var', dirname($state), $state] as $directory) {
    if (is_link($directory) || (file_exists($directory) && realpath($directory) !== $directory)) {
        throw new InvalidArgumentException('Invalid local state directory.');
    }
}
$service = new Application($state, getenv('OS_OPTICS_EXTENSIONS') === '1', getenv('OS_OPTICS_PROFILE') ?: 'optics');

$bridge = new OsHttpBridge(new Http($service));
$controller = new OsApiController($bridge);
$loader = new class($controller) extends AttributeClassLoader {
    public function __construct(private readonly OsApiController $controller)
    {
        parent::__construct();
    }

    protected function configureRoute(Route $route, ReflectionClass $class, ReflectionMethod $method, object $attr): void
    {
        $route->setDefault('_controller', $this->controller);
    }
};
$routeContext = new RequestContext();
$matcher = new UrlMatcher($loader->load(OsApiController::class), $routeContext);
$dispatcher = new EventDispatcher();
$dispatcher->addListener(KernelEvents::REQUEST, static function (RequestEvent $event) use ($matcher, $routeContext, $bridge): void {
    $request = $event->getRequest();
    // Match the SAPI request target and method. the HTTP service applies its own framing rules to both.
    $path = explode('?', $request->server->getString('REQUEST_URI'), 2)[0];
    $routeContext->setMethod($request->server->getString('REQUEST_METHOD'));
    try {
        $request->attributes->add($matcher->match($path));
    } catch (ResourceNotFoundException | MethodNotAllowedException) {
        $event->setResponse($bridge->handle(null, $request));
    }
});

return new HttpKernel($dispatcher, new ControllerResolver(), new RequestStack(), new ArgumentResolver());
