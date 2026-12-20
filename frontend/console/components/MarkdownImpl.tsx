import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

const cls = 'space-y-3 text-sm leading-relaxed [&_a]:text-sky-500 [&_a]:underline [&_code]:rounded [&_code]:bg-navy-700 [&_code]:px-1 [&_code]:font-mono [&_h1]:text-xl [&_h1]:font-medium [&_h2]:text-lg [&_h2]:font-medium [&_h3]:font-medium [&_h3]:text-white [&_li]:ml-5 [&_ol]:list-decimal [&_pre]:overflow-x-auto [&_pre]:rounded-token [&_pre]:bg-navy-800 [&_pre]:p-3 [&_pre_code]:bg-transparent [&_table]:w-full [&_td]:border [&_td]:border-slate [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-slate [&_th]:px-2 [&_th]:py-1 [&_ul]:list-disc'

export default function MarkdownImpl({ children, className = '' }: { children: string; className?: string }) {
  return (
    <div className={`${cls} ${className}`}>
      {/* Raw HTML is not rendered (react-markdown default), so announcement bodies can't inject markup. */}
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: ({ node: _n, ...p }) => <a {...p} target="_blank" rel="noreferrer noopener" /> }}>
        {children}
      </ReactMarkdown>
    </div>
  )
}
